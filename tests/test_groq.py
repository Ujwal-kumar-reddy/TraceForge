"""Use mocked transports to verify Groq without spending provider quota."""

import json
import httpx
import pytest
from fastapi.testclient import TestClient
from backend import diagnosis, main, providers


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("TRACEFORGE_DB", str(tmp_path / "workspace.sqlite3"))
    monkeypatch.setattr(main, "PUBLIC_DEMO", False)
    monkeypatch.setattr(providers, "_groq_calls", providers.deque())
    main.calls.clear()
    with TestClient(main.app, base_url="http://localhost") as client:
        yield client


def configure(client, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "fixture-key")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-20b")
    assert client.put("/api/settings", json={"provider": "groq"}).status_code == 200


def route(monkeypatch, handler):
    client = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kwargs: client(transport=httpx.MockTransport(handler), **kwargs),
    )


def test_groq_grounded_generation_and_model_override(client, monkeypatch):
    configure(client, monkeypatch)
    cfg = client.get("/api/settings").json()
    assert cfg["ai_configured"] and cfg["ai_model"] == "openai/gpt-oss-20b"
    raw = {"logs": "ERROR [api] HTTP 503 password=hunter2 gsk_example_secret_token"}
    local = client.post("/api/analyze", json=raw).json()
    assert local["ai"]["status"] == "consent_required"
    finding = local["finding"] | {
        "explanation": "Event #1. Mock response used for transport verification."
    }
    assert finding["references"]

    def serve(req):
        assert str(req.url) == "https://api.groq.com/openai/v1/chat/completions"
        assert req.headers["Authorization"] == "Bearer fixture-key"
        body = json.loads(req.content)
        assert body["model"] == "openai/gpt-oss-20b"
        assert body["response_format"] == {"type": "json_object"}
        context = json.loads(body["messages"][1]["content"])
        assert context["ml_findings"]["error_events"] == 1
        assert context["documents"][0]["id"] in finding["references"]
        assert all(
            secret not in str(context)
            for secret in ("hunter2", "gsk_example_secret_token", "fixture-key")
        )
        assert context["events"][0]["id"] in finding["evidence"]
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps(finding)},
                    }
                ]
            },
        )

    route(monkeypatch, serve)
    result = client.post(
        "/api/analyze", json=raw | {"consent": True, "consent_provider": "groq"}
    ).json()
    assert result["ai"]["status"] == "generated"
    assert result["finding"] == finding
    assert "fixture-key" not in json.dumps(result)
    cfg = client.put(
        "/api/settings", json={"provider": "groq", "model": "openai/gpt-oss-120b"}
    ).json()
    assert cfg["ai_model"] == "openai/gpt-oss-120b"


@pytest.mark.parametrize(
    ("remote", "status"),
    [
        (401, "authentication"),
        (429, "rate_limited"),
        (500, "unavailable"),
        (400, "rejected"),
        ("timeout", "timeout"),
        ("invalid", "invalid_response"),
    ],
)
def test_provider_failure_keeps_local_report(client, monkeypatch, remote, status):
    configure(client, monkeypatch)

    def serve(req):
        if remote == "timeout":
            raise httpx.ReadTimeout("Mock timeout", request=req)
        if remote == "invalid":
            return httpx.Response(
                200, json={"choices": [{"message": {"content": "{}"}}]}
            )
        return httpx.Response(remote, text="private upstream diagnostics")

    route(monkeypatch, serve)
    response = client.post(
        "/api/analyze", json={"logs": "ERROR HTTP 503", "consent": True}
    )
    assert response.status_code == 200 and response.json()["ai"]["status"] == status
    assert response.json()["origin"] == "Local ML + rules"
    assert "private upstream diagnostics" not in response.text


def test_public_groq_requires_consent_and_valid_code(client, monkeypatch):
    configure(client, monkeypatch)
    monkeypatch.setattr(main, "PUBLIC_DEMO", True)
    assert client.get("/api/settings").json()["provider"] == "local"
    code = "test-code long enough for fixture"
    monkeypatch.setenv("TRACEFORGE_GROQ_DEMO_TOKEN", code)
    sent = []
    monkeypatch.setattr(diagnosis, "request", lambda *args: sent.append(args) or "{}")
    logs = {"logs": "ERROR HTTP 503"}
    for options, status in [
        ({"ai_access_code": code}, "consent_required"),
        (
            {"consent": True, "consent_provider": "openai", "ai_access_code": code},
            "consent_required",
        ),
        ({"consent": True, "ai_access_code": "wrong"}, "access_denied"),
        ({"consent": True, "ai_access_code": code}, "invalid_response"),
    ]:
        r = client.post("/api/analyze", json=logs | options).json()
        assert r["ai"]["status"] == status and not r["saved"]
        assert code not in json.dumps(r)
    assert len(sent) == 1 and code not in str(sent)
    assert client.get("/api/reports").json() == []


def test_groq_app_request_budget(monkeypatch):
    monkeypatch.setattr(providers, "_groq_calls", providers.deque())
    monkeypatch.setattr(providers, "monotonic", lambda: 100)
    for _ in range(5):
        providers.limit_groq()
    with pytest.raises(providers.ProviderFailure) as failure:
        providers.limit_groq()
    assert failure.value.status == "rate_limited"

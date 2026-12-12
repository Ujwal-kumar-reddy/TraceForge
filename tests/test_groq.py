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
        assert body["response_format"] == {
            "type": "json_schema",
            "json_schema": {
                "name": "traceforge_finding",
                "strict": True,
                "schema": diagnosis.Finding.model_json_schema(),
            },
        }
        assert body["reasoning_effort"] == "low"
        assert "reasoning_format" not in body
        context = json.loads(body["messages"][1]["content"])
        assert "schema" not in context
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
                        "message": {
                            "content": json.dumps(finding),
                            "reasoning": "Separate reasoning must never become a finding.",
                        },
                    }
                ]
            },
        )

    route(monkeypatch, serve)
    result = client.post(
        "/api/analyze", json=raw | {"consent": True, "consent_provider": "groq"}
    ).json()
    assert result["ai"]["status"] == "generated"
    assert result["ai"]["response_received"]
    assert result["finding"] == finding
    assert "fixture-key" not in json.dumps(result)
    cfg = client.put(
        "/api/settings", json={"provider": "groq", "model": "openai/gpt-oss-120b"}
    ).json()
    assert cfg["ai_model"] == "openai/gpt-oss-120b"


@pytest.mark.parametrize(
    ("remote", "status", "stage"),
    [
        (401, "authentication", "http"),
        (429, "rate_limited", "http"),
        (500, "unavailable", "http"),
        (400, "rejected", "http"),
        ("timeout", "timeout", "transport"),
        ("bad_envelope", "invalid_response", "envelope"),
        ("truncated", "invalid_response", "envelope"),
        ("bad_json", "invalid_response", "json"),
        ("invalid", "invalid_response", "schema"),
        ("ungrounded", "invalid_response", "grounding"),
    ],
)
def test_provider_failure_keeps_local_report(client, monkeypatch, caplog, remote, status, stage):
    configure(client, monkeypatch)

    local = client.post("/api/analyze", json={"logs": "ERROR HTTP 503"}).json()

    def serve(req):
        if remote == "timeout":
            raise httpx.ReadTimeout("Mock timeout", request=req)
        if remote == "bad_envelope":
            return httpx.Response(200, text="private upstream diagnostics")
        if remote in {"truncated", "bad_json", "invalid", "ungrounded"}:
            content = {
                "truncated": "{}",
                "bad_json": '{"private upstream diagnostics":',
                "invalid": '{"title":"private upstream diagnostics"}',
                "ungrounded": json.dumps(local["finding"] | {"references": ["999:99"]}),
            }[remote]
            return httpx.Response(
                200,
                json={"choices": [{
                    "finish_reason": "length" if remote == "truncated" else "stop",
                    "message": {"content": content},
                }]},
            )
        return httpx.Response(remote, text="private upstream diagnostics")

    route(monkeypatch, serve)
    response = client.post(
        "/api/analyze", json={"logs": "ERROR HTTP 503", "consent": True}
    )
    assert response.status_code == 200 and response.json()["ai"]["status"] == status
    assert response.json()["origin"] == "Local ML + rules"
    assert response.json()["finding"] == local["finding"]
    assert response.json()["ai"]["attempted_ids"] == [1]
    assert response.json()["ai"]["response_received"] is (remote != "timeout")
    assert f"stage={stage}" in caplog.text
    assert "private upstream diagnostics" not in response.text + caplog.text
    assert "fixture-key" not in response.text + caplog.text


def test_public_groq_requires_consent_and_valid_code(client, monkeypatch, caplog):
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
    assert "stage=authorization" in caplog.text
    assert code not in caplog.text
    assert client.post("/api/connection", json={"provider": "groq"}).status_code == 403


def test_955_character_access_code_is_rejected_before_provider_or_stream(client, monkeypatch, caplog):
    configure(client, monkeypatch)
    monkeypatch.setattr(main, "PUBLIC_DEMO", True)
    monkeypatch.setenv("TRACEFORGE_GROQ_DEMO_TOKEN", "configured-fixture-code-only")
    sent = []
    route(monkeypatch, lambda req: sent.append(req))
    code = "x" * 955
    response = client.post(
        "/api/analyze?stream=true",
        json={"logs": "ERROR HTTP 503", "consent": True, "consent_provider": "groq", "ai_access_code": code},
    )
    assert response.status_code == 422
    assert response.json() == {"detail": "Enter a demo access code of at most 256 characters."}
    assert code not in response.text + caplog.text
    assert "stage=request_validation" in caplog.text
    assert not sent


@pytest.mark.parametrize("model", ["openai/gpt-oss-20b", "openai/gpt-oss-120b", "other-model"])
def test_groq_response_format_matches_model_capability(model):
    schema = diagnosis.Finding.model_json_schema()
    _, _, body = providers.groq_request(model, "unused", {"schema": schema})
    strict = model != "other-model"
    assert body["response_format"]["type"] == ("json_schema" if strict else "json_object")
    assert ("schema" in json.loads(body["messages"][1]["content"])) is not strict
    assert ("reasoning_effort" in body) is strict
    _, _, connection = providers.groq_request(model, "unused", {"task": "Return a JSON object."})
    assert connection["response_format"] == {"type": "json_object"}



def test_groq_app_request_budget(monkeypatch):
    monkeypatch.setattr(providers, "_groq_calls", providers.deque())
    monkeypatch.setattr(providers, "monotonic", lambda: 100)
    for _ in range(5):
        providers.limit_groq()
    with pytest.raises(providers.ProviderFailure) as failure:
        providers.limit_groq()
    assert failure.value.status == "rate_limited"

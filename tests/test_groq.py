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


@pytest.mark.parametrize(
    ("logs", "explanation", "title", "source_id"),
    [
        (
            "ERROR [api] HTTP 503 password=hunter2 gsk_example_secret_token",
            "Event #1 records HTTP 503. Source 5:1 provides general status guidance.",
            "HTTP 503 service unavailable",
            "5:1",
        ),
        (
            "ModuleNotFoundError: No module named 'pandas'",
            "Event #1: Python reported ModuleNotFoundError. Source 1:1 describes the exception.",
            "Python module import failure",
            "1:1",
        ),
    ],
)
def test_groq_grounded_generation_and_model_override(
    client, monkeypatch, logs, explanation, title, source_id
):
    configure(client, monkeypatch)
    cfg = client.get("/api/settings").json()
    assert cfg["ai_configured"] and cfg["ai_model"] == "openai/gpt-oss-20b"
    raw = {"logs": logs}
    local = client.post("/api/analyze", json=raw).json()
    assert local["ai"]["status"] == "consent_required"
    finding = local["finding"] | {"explanation": explanation, "title": title}
    assert finding["references"] == [source_id]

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
                "schema": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": list(diagnosis.Finding.model_fields),
                    "properties": {
                        "verification": {"type": "array", "items": {"type": "string"}},
                        "missing": {"type": "array", "items": {"type": "string"}},
                        "title": {"type": "string"},
                        "category": {"type": "string"},
                        "explanation": {"type": "string"},
                        "root_cause": {"type": "string"},
                        "evidence": {"type": "array", "items": {"type": "integer", "enum": [1]}},
                        "alternatives": {"type": "array", "items": {"type": "string"}},
                        "components": {"type": "array", "items": {"type": "string"}},
                        "severity": {
                            "type": "string",
                            "enum": ["info", "warning", "error", "critical"],
                        },
                        "reasoning": {"type": "string"},
                        "steps": {"type": "array", "items": {"type": "string"}},
                        "code": {"type": ["string", "null"]},
                        "prevention": {"type": "array", "items": {"type": "string"}},
                        "references": {"type": "array", "items": {"type": "string", "enum": [source_id]}},
                        "limitations": {"type": "string"},
                    },
                },
            },
        }
        assert set(body) == {"model", "response_format", "messages", "max_completion_tokens"}
        context = json.loads(body["messages"][1]["content"])
        assert "schema" not in context
        assert context["ml_findings"]["error_events"] == 1
        assert context["documents"] == [
            {"id": c["id"], "title": c["title"], "text": c["text"]} for c in local["sources"]
        ]
        assert "documents[].id" in body["messages"][0]["content"]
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
    assert result["sources"] == local["sources"]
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
    assert len(providers._groq_calls) == 1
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
    assert "reasoning_effort" not in body
    _, _, connection = providers.groq_request(model, "unused", {"task": "Return a JSON object."})
    assert connection["response_format"] == {"type": "json_object"}



@pytest.mark.parametrize("field", ["verification", "missing", "evidence", "steps"])
def test_groq_wire_schema_preserves_required_nonempty_lists_locally(
    client, monkeypatch, field
):
    configure(client, monkeypatch)
    raw = {"logs": "ERROR [api] HTTP 503"}
    local = client.post("/api/analyze", json=raw).json()
    generated = local["finding"] | {"explanation": "Event #1 records HTTP 503.", field: []}

    def serve(req):
        wire = json.loads(req.content)["response_format"]["json_schema"]["schema"]
        assert wire["properties"][field]["type"] == "array"
        assert field in wire["required"]
        assert "minItems" not in wire["properties"][field]
        return httpx.Response(
            200, json={"choices": [{"message": {"content": json.dumps(generated)}}]}
        )

    route(monkeypatch, serve)
    report = client.post("/api/analyze", json=raw | {"consent": True}).json()
    assert report["ai"]["status"] == "invalid_response"
    assert "schema validation" in report["reason"]
    assert report["finding"] == local["finding"]


@pytest.mark.parametrize(
    ("error", "labels"),
    [
        (
            {
                "type": "invalid_request_error",
                "code": "invalid_json_schema",
                "param": "response_format.json_schema.schema",
                "message": "Invalid schema: minItems is not supported. private-payload",
                "failed_generation": "fixture-key private-access-code",
            },
            "category=schema_rejected code=invalid_json_schema "
            "field=response_format.json_schema.schema schema_keyword=minItems",
        ),
        (
            {
                "type": "invalid_request_error",
                "code": "json_validate_failed",
                "message": "Generated response did not match the schema. private-payload",
                "failed_generation": "fixture-key private-access-code",
            },
            "category=generation_validation code=json_validate_failed field=- schema_keyword=-",
        ),
        (
            {
                "type": "invalid_request_error",
                "code": "private-access-code",
                "param": "fixture-key",
                "message": "private-payload",
            },
            "category=request_validation code=- field=- schema_keyword=-",
        ),
        ("private-payload", "category=unclassified code=- field=- schema_keyword=-"),
    ],
)
def test_groq_http_400_reports_only_allowlisted_diagnostics(
    client, monkeypatch, caplog, error, labels
):
    configure(client, monkeypatch)
    formats = []

    def serve(req):
        formats.append(json.loads(req.content)["response_format"]["type"])
        return httpx.Response(400, json={"error": error})

    route(monkeypatch, serve)
    response = client.post(
        "/api/analyze", json={"logs": "ERROR HTTP 503", "consent": True}
    )
    assert response.status_code == 200
    report = response.json()
    if isinstance(error, dict) and error.get("code") == "json_validate_failed":
        assert formats == ["json_schema", "json_object"]
        assert report["ai"]["status"] == "generation_validation"
        assert "passed its JSON validation" in report["reason"]
    else:
        assert formats == ["json_schema"]
        assert report["ai"]["status"] == "rejected"
        assert "response format support" in report["reason"]
    assert report["ai"]["response_received"]
    assert report["origin"] == "Local ML + rules"
    assert f"status=400 format=json_schema {labels}" in caplog.text
    for secret in ("private-payload", "fixture-key", "private-access-code"):
        assert secret not in caplog.text + response.text


def generation_error():
    return httpx.Response(
        400,
        json={
            "error": {
                "type": "invalid_request_error",
                "code": "json_validate_failed",
                "message": "Generated response did not match the schema.",
                "failed_generation": "private-invalid-generation-marker",
            },
        },
    )


@pytest.mark.parametrize(
    ("outcome", "expected_status"),
    [
        ("grounded", "generated"),
        ("provider_rejected", "generation_validation"),
        ("bad_json", "invalid_response"),
        ("bad_schema", "invalid_response"),
        ("unknown_evidence", "invalid_response"),
        ("unknown_source", "invalid_response"),
        ("truncated", "invalid_response"),
        ("timeout", "timeout"),
        ("local_budget", "rate_limited"),
    ],
)
def test_exact_groq_generation_failure_has_one_bounded_recovery(
    client, monkeypatch, caplog, outcome, expected_status
):
    configure(client, monkeypatch)
    raw = {"logs": "ERROR [api] HTTP 503"}
    local = client.post("/api/analyze", json=raw).json()
    finding = local["finding"] | {"explanation": "Event #1: HTTP 503 was reported."}
    assert finding["references"]
    formats = []
    first_context = None
    if outcome == "local_budget":
        monkeypatch.setattr(providers, "monotonic", lambda: 100)
        providers._groq_calls.extend([100] * 4)

    def serve(req):
        nonlocal first_context
        assert str(req.url) == "https://api.groq.com/openai/v1/chat/completions"
        assert req.headers["Authorization"] == "Bearer fixture-key"
        body = json.loads(req.content)
        assert body["model"] == "openai/gpt-oss-20b"
        assert body["max_completion_tokens"] == 4096
        system = body["messages"][0]["content"]
        context = json.loads(body["messages"][1]["content"])
        fmt = body["response_format"]["type"]
        formats.append(fmt)
        if len(formats) == 1:
            assert system == providers.SYSTEM
            assert body["response_format"]["json_schema"]["strict"] is True
            assert set(context) == {"events", "documents", "ml_findings"}
            first_context = context
            return generation_error()

        assert len(formats) == 2
        assert system.startswith(providers.SYSTEM)
        assert "Event #<id>:" in system
        assert body["response_format"] == {"type": "json_object"}
        assert context.pop("schema") == diagnosis.finding_schema(
            [1], [source["id"] for source in local["sources"]]
        )
        assert context == first_context
        if outcome == "provider_rejected":
            return generation_error()
        if outcome == "timeout":
            raise httpx.ReadTimeout("private HTTP failure detail", request=req)
        content = {
            "bad_json": '{"private-invalid-generation-marker":',
            "bad_schema": json.dumps(finding | {"steps": []}),
            "unknown_evidence": json.dumps(finding | {"evidence": [99]}),
            "unknown_source": json.dumps(finding | {"references": ["999:999"]}),
        }.get(outcome, json.dumps(finding))
        return httpx.Response(
            200,
            json={"choices": [{
                "finish_reason": "length" if outcome == "truncated" else "stop",
                "message": {"content": content},
            }]},
        )

    route(monkeypatch, serve)
    response = client.post("/api/analyze", json=raw | {"consent": True})
    assert response.status_code == 200
    report = response.json()
    assert report["ai"]["status"] == expected_status
    assert report["ai"]["response_received"]
    assert report["ai"]["attempted_ids"] == [1]
    if outcome == "local_budget":
        assert formats == ["json_schema"]
        assert len(providers._groq_calls) == 5
    else:
        assert formats == ["json_schema", "json_object"]
        assert len(providers._groq_calls) == 2
    if outcome == "grounded":
        assert report["finding"] == finding
        assert report["origin"] == "groq / openai/gpt-oss-20b"
    else:
        assert report["finding"] == local["finding"]
        assert report["origin"] == "Local ML + rules"
    assert "fixture-key" not in response.text + caplog.text
    assert "private-invalid-generation-marker" not in response.text + caplog.text
    assert "private HTTP failure detail" not in response.text + caplog.text


def test_json_object_mode_does_not_retry_generation_failure(client, monkeypatch):
    configure(client, monkeypatch)
    assert client.put(
        "/api/settings", json={"provider": "groq", "model": "fixture-json-model"}
    ).status_code == 200
    formats = []

    def serve(req):
        formats.append(json.loads(req.content)["response_format"]["type"])
        return generation_error()

    route(monkeypatch, serve)
    report = client.post(
        "/api/analyze", json={"logs": "ERROR [api] HTTP 503", "consent": True}
    ).json()
    assert formats == ["json_object"]
    assert report["ai"]["status"] == "generation_validation"
    assert report["origin"] == "Local ML + rules"


def test_groq_app_request_budget(monkeypatch):
    monkeypatch.setattr(providers, "_groq_calls", providers.deque())
    monkeypatch.setattr(providers, "monotonic", lambda: 100)
    for _ in range(5):
        providers.limit_groq()
    with pytest.raises(providers.ProviderFailure) as failure:
        providers.limit_groq()
    assert failure.value.status == "rate_limited"

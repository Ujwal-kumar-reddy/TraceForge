import json
import pytest
from backend.engine import analyze
from backend.examples import spike
from backend import diagnosis, main
from evaluation.regression import CASES
from fastapi.testclient import TestClient

DB = """2026-12-12T10:03:00Z ERROR database Connection timeout
2026-12-12T10:03:03Z ERROR payment Payment failed"""


def local(text):
    return diagnosis.diagnose(analyze(text), main.DEMO_DOCUMENTS, "local", "", False)


def test_service():
    r = analyze(DB)
    assert r["affected"] == ["database", "payment"]
    assert [e["message"] for e in r["logs"]] == ["Connection timeout", "Payment failed"]
    assert r["hypotheses"][0]["seconds"] == 3
    assert r["hypotheses"][0]["evidence"] == [1, 2]
    assert not analyze(DB.replace("payment ", ""))["hypotheses"]
    assert analyze("ERROR Connection timeout")["services"] == {"unknown": 1}


def test_more_formats():
    r = analyze(
        '{"service":{"name":"checkout"},"@timestamp":"2026-01-01T01:23:45Z","message":"error"}'
    )
    assert (
        r["affected"] == ["checkout"] and r["timeline"][0]["time"] == "2026-01-01T01:23"
    )
    r = analyze('127.0.0.1 - - [12/Dec/2026:12:03:01 +0200] "GET / HTTP/1.1" 503 13')
    assert r["errors"] == 1 and r["timeline"][0]["time"] == "2026-12-12T10:03"
    assert r["logs"][0]["category"] == "HTTP"
    assert (
        analyze('Error: Cannot find module "foo"\n    at Module.load (x:3:1)')["total"]
        == 1
    )


def test_specific():
    f = local(CASES[0][0])["finding"]
    assert (
        "python -m pip show pandas" in f["code"]
        and "python -m pip install pandas" in f["code"]
    )
    assert "import pandas" in f["verification"][0]
    assert (
        "pip install"
        not in local("ModuleNotFoundError: No module named 'untrusted'")["finding"][
            "code"
        ]
    )


@pytest.mark.parametrize("text,expected", CASES)
def test_curated_topics(text, expected):
    assert {s["title"] for s in local(text)["sources"]} == set(expected)


def test_clusters():
    r = analyze(
        "ERROR HTTP 503 request_id=hello\nERROR HTTP 503 request_id=world\nERROR HTTP 404 request_id=hello"
    )
    assert [g["evidence"] for g in r["groups"]] == [[1, 2], [3]]
    assert r["duplicates"] == 1


def test_spike():
    r = analyze(spike())
    assert (r["total"], r["errors"]) == (210, 60)
    assert [b["time"][-5:] for b in r["timeline"] if b["anomaly"]] == [
        "10:15",
        "10:16",
        "10:17",
    ]
    assert len(r["groups"]) == 1


@pytest.mark.parametrize("kind", ["normal", "growth", "volume", "repeated"])
def test_shifts(kind):
    lines = []
    for i in range(30):
        count = 80 if kind == "volume" and i == 20 else 5
        errors = (
            max(i - 16, 0)
            if kind == "growth"
            else (3 if kind == "repeated" and i >= 17 else 0)
        )
        lines.extend(f"2026-12-12T10:{i:02}:00Z INFO [api] OK" for _ in range(count))
        lines.extend(
            f"2026-12-12T10:{i:02}:00Z ERROR [api] Request failed"
            for _ in range(errors)
        )
    r = analyze("\n".join(lines))
    if kind == "normal":
        assert not r["anomalies"]
    if kind == "volume":
        assert r["anomalies"] == 1 and r["errors"] == 0
    if kind in ("growth", "repeated"):
        assert r["anomalies"] and len(r["groups"]) == 1


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"root_cause": "ETIMEDOUT"}, "unsupported_detail"),
        ({"explanation": "#1 ECONNREFUSED"}, "unsupported_detail"),
        ({"alternative": "unknown field"}, None),
        ({"root_cause": "payment gateway failed"}, "unsupported_technology"),
        ({"components": ["gateway"]}, "unknown_component"),
        ({"references": ["123:88"]}, "unknown_source_id"),
        ({"steps": []}, None),
        ({"steps": [" "]}, "blank_required_text"),
        ({"explanation": "#1 There were 2 events"}, "unsupported_total"),
        ({"root_cause": "PostgreSQL was down"}, "unsupported_technology"),
        ({"explanation": "#1 and #77"}, "uncited_inline_event_id"),
        ({"explanation": "No citation"}, "missing_explanation_citation"),
        ({"root_cause": "Check /private/path"}, "unsupported_detail"),
        ({"evidence": [99]}, "unknown_evidence_id"),
        ({"reasoning": "The root cause is a timeout."}, "unsupported_certainty"),
        ({"explanation": "#1: Source 10:03 describes the issue."}, "uncited_inline_source_id"),
        ({"reasoning": "Go to https://private-response-fixture.example"}, "unexpected_url"),
    ],
)
def test_ungrounded(monkeypatch, caplog, change, reason):
    local_finding = local(DB)["finding"]
    f = local_finding | change | {"limitations": "private-response-marker"}
    monkeypatch.setattr(diagnosis, "request", lambda *a: json.dumps(f))
    result = diagnosis.diagnose(analyze(DB), main.DEMO_DOCUMENTS, "groq", "model", True)
    assert (
        result["ai"]["status"] == "invalid_response"
        and result["origin"] == "Local ML + rules"
        and result["finding"] == local_finding
    )
    if reason:
        assert f"stage=grounding reason={reason}" in caplog.text
    else:
        assert "stage=schema" in caplog.text and "stage=grounding" not in caplog.text
    assert "private-response-marker" not in caplog.text
    assert "private-response-fixture" not in caplog.text
    assert "/private/path" not in caplog.text
    assert "123:88" not in caplog.text


@pytest.mark.parametrize(
    ("explanation", "status", "reason"),
    [
        ("Event #2: HTTP 503 at 10:03.", "generated", None),
        ("Event #2: HTTP 503 at 10:03:00.", "generated", None),
        ("Event #2: HTTP 503. Source 5:1 records general status guidance.", "generated", None),
        ("Event #2: HTTP 503. Source: 10:03:00 explains the failure.", "invalid_response", "uncited_inline_source_id"),
        ("Event #2: HTTP 503. Source 10:03 covers the failure.", "invalid_response", "uncited_inline_source_id"),
        ("Event #2: HTTP 404.", "invalid_response", "unsupported_detail"),
        ("Event #2: The API emitted 503 errors.", "invalid_response", "unsupported_total"),
        ("Event #2: HTTP 503 at 10:0.", "invalid_response", "uncited_inline_source_id"),
        ("Event #2: HTTP 503; earlier event 1 failed.", "invalid_response", "uncited_inline_event_id"),
        ("Event #2: HTTP 503. Python handled the response.", "invalid_response", "unsupported_technology"),
    ],
)
def test_grounding_distinguishes_prompt_ids_times_and_details(
    monkeypatch, caplog, explanation, status, reason
):
    raw = "INFO [api] Ready\n2026-12-12T10:03:00Z ERROR [api] HTTP 503"
    finding = local(raw)["finding"] | {"explanation": explanation}

    def provider_request(provider, model, payload):
        assert [event["id"] for event in payload["events"]] == [2]
        assert [source["id"] for source in payload["documents"]] == ["5:1"]
        return json.dumps(finding)

    monkeypatch.setattr(diagnosis, "request", provider_request)
    report = diagnosis.diagnose(analyze(raw), main.DEMO_DOCUMENTS, "groq", "model", True)
    assert report["ai"]["status"] == status
    if reason:
        assert f"stage=grounding reason={reason}" in caplog.text
        assert report["finding"] == local(raw)["finding"]
    else:
        assert report["finding"] == finding


def test_totals(monkeypatch):
    raw = DB + "\nERROR [payment] Payment failed" * 3 + "\nINFO request OK" * 5

    def request(provider, model, payload):
        stats = payload["ml_findings"]
        assert (
            stats["total_events"],
            stats["error_events"],
            stats["affected_services"],
            stats["total_groups"],
            len(payload["events"]),
        ) == (10, 5, 2, 2, 2)
        return json.dumps(local(raw)["finding"])

    monkeypatch.setattr(diagnosis, "request", request)
    r = diagnosis.diagnose(analyze(raw), main.DEMO_DOCUMENTS, "groq", "model", True)
    assert r["ai"]["status"] == "generated" and len(r["ai"]["attempted_ids"]) == 2


def test_session(monkeypatch, tmp_path):
    monkeypatch.setenv("TRACEFORGE_DB", str(tmp_path / "local.db"))
    main.calls.clear()
    with TestClient(main.app, base_url="http://localhost") as c:
        assert not c.get("/api/settings").json()["retain"]
        assert not c.post("/api/analyze", json={"logs": DB}).json()["saved"]
        c.put("/api/settings", json={"retain": True})
        assert not c.post(
            "/api/analyze", json={"logs": c.get("/api/spike").json(), "sample": True}
        ).json()["saved"]
        assert not c.get("/api/reports").json()


def test_stream(monkeypatch):
    monkeypatch.setattr(main, "PUBLIC_DEMO", True)
    main.calls.clear()
    with TestClient(main.app, base_url="http://localhost") as c:
        r = c.post("/api/analyze?stream=true", json={"logs": DB})
        messages = [json.loads(line) for line in r.text.splitlines()]
        assert [m["stage"] for m in messages[:-1]] == [
            "Parsing events",
            "Identifying errors",
            "Grouping similar failures",
            "Checking for unusual activity",
            "Retrieving relevant knowledge",
            "Generating investigation",
        ]
        assert messages[-1]["report"]["affected"] == ["database", "payment"]
        error = c.post("/api/analyze?stream=true", json={"logs": " "})
        assert json.loads(error.text.splitlines()[-1])["error"]


def test_existing_workspace_migration(tmp_path, monkeypatch):
    from backend import store

    monkeypatch.setenv("TRACEFORGE_DB", str(tmp_path / "legacy.db"))
    store.init()
    with store.db() as c:
        c.execute("DELETE FROM docs WHERE id>9 OR id=2")
        c.execute("INSERT INTO docs(title,body,url) VALUES('Personal','My notes',NULL)")
        c.execute("INSERT INTO cases VALUES('old','2026-10-01','Keep',1,0,'{}')")
        c.execute(
            "UPDATE config SET data=?",
            (json.dumps(store.DEFAULT | {"provider": "groq", "retain": True}),),
        )
        c.execute("PRAGMA user_version=0")
    store.init()
    store.init()
    titles = [d["title"] for d in store.docs()]
    assert (
        titles.count("Socket timeouts") == 1
        and "Personal" in titles
        and "Node.js system errors" not in titles
    )
    assert store.settings()["provider"] == "groq" and not store.settings()["retain"]
    with store.db() as c:
        assert c.execute("SELECT title FROM cases").fetchone()[0] == "Keep"


def test_fuzzy_group():
    r = analyze(
        "ERROR [api] Connection timeout while waiting on a response from upstream alpha\nERROR [api] Connection timeout while waiting on a response from upstream beta"
    )
    assert (
        not r["duplicates"]
        and len(r["groups"]) == 1
        and r["groups"][0]["id"].startswith("C")
    )

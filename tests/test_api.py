import json
import pytest
from fastapi.testclient import TestClient
from backend.main import app, calls
from backend import diagnosis


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("TRACEFORGE_DB", str(tmp_path / "test.sqlite3"))
    calls.clear()
    with TestClient(app, base_url="http://localhost") as c:
        yield c


def test_lifecycle(client):
    assert client.put("/api/settings", json={"retain": True}).status_code == 200
    c = client
    assert c.get("/").status_code == 200 and c.get("/api/reports").json() == []
    assert c.get("/api/preview").json()["total"] == 219
    a = c.post("/api/analyze", json={"logs": c.get("/api/sample").json()}).json()
    path = "/api/reports/" + a["id"]
    assert c.get(path).json() == a == c.get(path + "/export").json()
    assert a["id"] == c.get("/api/reports").json()[0]["id"]
    assert c.delete(path).status_code == 200 and c.get(path).status_code == 404


def test_documents_privacy(client):
    c = client
    doc = c.post(
        "/api/documents",
        json={
            "title": "Neptune worker",
            "body": "Neptune worker flux capacitor exhausted. Restart the specific worker after collecting metrics.",
        },
    )
    assert doc.status_code == 201
    config = c.get("/api/settings").json() | {"retain": False}
    assert c.put("/api/settings", json=config).status_code == 200
    r = c.post(
        "/api/analyze",
        json={
            "logs": "ERROR [app] Neptune worker flux capacitor exhausted password=hunter2"
        },
    ).json()
    assert (
        "hunter2" not in json.dumps(r)
        and not r["saved"]
        and not c.get("/api/reports").json()
    )
    assert r["sources"][0]["id"].split(":")[0] == str(doc.json()["id"])
    assert c.delete("/api/documents/" + str(doc.json()["id"])).status_code == 200


def test_consent_and_invalid_model_output(client, monkeypatch):
    c = client
    cfg = c.get("/api/settings").json() | {"provider": "gemini"}
    c.put("/api/settings", json=cfg)
    calls = []

    def stub(*args):
        calls.append(args)
        return '{"evidence":[999]}'

    monkeypatch.setattr(diagnosis, "request", stub)
    payload = {"logs": "ERROR [api] HTTP 503 token=secret-key"}
    r = c.post("/api/analyze", json=payload).json()
    assert not calls and r["origin"] == "Local ML + rules"
    r = c.post("/api/analyze", json=payload | {"consent": True}).json()
    assert len(calls) == 1 and "secret-key" not in str(calls)
    assert r["origin"] == "Local ML + rules" and "validation" in r["reason"]
    out = r["finding"] | {"evidence": [999]}
    monkeypatch.setattr(diagnosis, "request", lambda *a: json.dumps(out))
    assert (
        c.post("/api/analyze", json=payload | {"consent": True}).json()["origin"]
        == "Local ML + rules"
    )
    out["evidence"] = [1]
    assert (
        "gemini /"
        in c.post("/api/analyze", json=payload | {"consent": True}).json()["origin"]
    )


def test_requests(client):
    assert client.post("/api/analyze", json={"logs": "  "}).status_code == 422
    assert (
        client.post(
            "/api/analyze",
            json={"logs": "ok"},
            headers={"Origin": "https://elsewhere.example"},
        ).status_code
        == 403
    )
    assert client.post("/api/analyze", content=b"x" * 4200000).status_code == 413
    assert client.put("/api/settings", json={"fraction": 0.9}).status_code == 422
    assert client.post("/api/connection", json={"provider": "local"}).status_code == 200
    assert client.post("/api/analyze", json={"logs": "ok\n" * 5001}).status_code == 413
    for _ in range(30):
        client.post("/api/connection", json={"provider": "local"})
    assert client.post("/api/connection", json={"provider": "local"}).status_code == 429


def test_obsolete_import(client):
    from pathlib import Path

    raw = (
        Path(__file__).resolve().parents[1] / "samples/obsolete-import.txt"
    ).read_text()
    r = client.post("/api/analyze", json={"logs": raw}).json()
    assert (
        r["finding"]["code"] == "from sklearn.model_selection import train_test_split"
    )
    assert any("train_test_split" in c["title"] for c in r["sources"])


def test_redacted_errors_and_database_failure(client, monkeypatch):
    import sqlite3
    from backend import store

    r = client.post("/api/analyze", json={"logs": {"password": "secret-test"}})
    assert r.status_code == 422 and "secret-test" not in r.text

    def broken():
        raise sqlite3.OperationalError("internal path or disk error")

    monkeypatch.setattr(store, "db", broken)
    r = client.get("/api/reports")
    assert r.status_code == 503 and "internal path" not in r.text
    assert (
        client.get("/api/sample", headers={"Host": "untrusted.example"}).status_code
        == 400
    )

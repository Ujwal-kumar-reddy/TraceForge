from fastapi.testclient import TestClient
from backend import main


def test_public_demo_accepts_render_origin_without_a_database(monkeypatch):
    monkeypatch.setattr(main, "PUBLIC_DEMO", True)
    monkeypatch.setattr(main, "EXTERNAL_URL", "https://traceforge.example")
    monkeypatch.setattr(
        main.store,
        "db",
        lambda: (_ for _ in ()).throw(AssertionError("Public demo accessed SQLite")),
    )
    monkeypatch.setattr(
        main,
        "ask",
        lambda *args: (_ for _ in ()).throw(
            AssertionError("Public demo accessed a provider")
        ),
    )
    main.calls.clear()
    with TestClient(main.app, base_url="http://localhost") as client:
        assert client.get("/healthz").json() == {"status": "ok"}
        assert client.get("/api/settings").json()["public_demo"]
        assert client.get("/api/documents").json()
        r = client.post(
            "/api/analyze",
            headers={"Origin": "https://traceforge.example"},
            json={"logs": "ERROR [api] HTTP 503", "consent": True},
        )
        assert r.status_code == 200 and not r.json()["saved"]
        assert r.json()["origin"] == "Local ML + rules"
        assert client.get("/api/reports").json() == []
        assert client.get("/api/reports/" + r.json()["id"]).status_code == 404
        assert client.post("/api/documents", json={}).status_code == 403
        assert client.put("/api/settings", json={}).status_code == 403
        assert (
            client.post("/api/connection", json={"provider": "openai"}).status_code
            == 403
        )
        assert (
            client.post(
                "/api/analyze", headers={"Origin": "https://foreign.example"}, json={}
            ).status_code
            == 403
        )

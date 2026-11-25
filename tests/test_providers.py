"""HTTP transport contracts with deterministic fake remote responses."""

import httpx
import pytest
from backend import diagnosis


@pytest.mark.parametrize("provider", ["gemini", "openai"])
def test_adapter_transport(monkeypatch, provider):
    monkeypatch.setenv(diagnosis.PROVIDERS[provider][0], "test-key")
    original = httpx.Client

    def serve(req):
        assert req.url.scheme == "https" and b"untrusted" in req.content
        if provider == "openai":
            assert req.headers["Authorization"] == "Bearer test-key"
            return httpx.Response(
                200, json={"choices": [{"message": {"content": "{}"}}]}
            )
        assert req.headers["x-goog-api-key"] == "test-key"
        return httpx.Response(
            200, json={"candidates": [{"content": {"parts": [{"text": "{}"}]}}]}
        )

    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kwargs: original(transport=httpx.MockTransport(serve), **kwargs),
    )
    assert diagnosis.request(provider, "test-model", {"event": "observation"}) == "{}"

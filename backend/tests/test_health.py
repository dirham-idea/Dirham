"""FR-AI-05: GET /health/llm must report real reachability, not just that
the endpoint exists. Mocked at the HTTP boundary — no Ollama call."""

from app.api import health
from app.config import settings


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


class _FakeAsyncClient:
    def __init__(self, response=None, error=None):
        self._response = response
        self._error = error

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get(self, url):
        if self._error:
            raise self._error
        return self._response


async def test_check_ollama_reachable_reports_missing_models(monkeypatch):
    monkeypatch.setattr(settings, "OLLAMA_MODEL", "qwen3:14b")
    monkeypatch.setattr(settings, "SUGGESTIONS_OLLAMA_MODEL", "qwen2.5:7b")
    monkeypatch.setattr(settings, "OLLAMA_EMBED_MODEL", "nomic-embed-text")

    response = _FakeResponse({"models": [{"name": "qwen3:14b"}]})
    monkeypatch.setattr(health.httpx, "AsyncClient", lambda timeout=5: _FakeAsyncClient(response=response))

    result = await health._check_ollama()

    assert result["reachable"] is True
    assert result["missing_models"] == ["nomic-embed-text", "qwen2.5:7b"]


async def test_check_ollama_unreachable_reports_error_not_silent_pass(monkeypatch):
    monkeypatch.setattr(
        health.httpx, "AsyncClient", lambda timeout=5: _FakeAsyncClient(error=ConnectionError("refused"))
    )

    result = await health._check_ollama()

    assert result["reachable"] is False
    assert "error" in result

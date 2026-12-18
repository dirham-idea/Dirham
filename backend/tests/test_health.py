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

    async def get(self, url, **kwargs):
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


async def test_check_ollama_treats_untagged_model_as_latest(monkeypatch):
    # `ollama pull nomic-embed-text` lists as `nomic-embed-text:latest`.
    monkeypatch.setattr(settings, "OLLAMA_MODEL", "qwen3:14b")
    monkeypatch.setattr(settings, "SUGGESTIONS_OLLAMA_MODEL", "qwen2.5:7b")
    monkeypatch.setattr(settings, "OLLAMA_EMBED_MODEL", "nomic-embed-text")

    response = _FakeResponse({"models": [{"name": "nomic-embed-text:latest"}, {"name": "qwen3:14b-q8"}]})
    monkeypatch.setattr(health.httpx, "AsyncClient", lambda timeout=5: _FakeAsyncClient(response=response))

    result = await health._check_ollama()

    # nomic matches its :latest; a tagged model still needs its exact tag.
    assert result["missing_models"] == ["qwen2.5:7b", "qwen3:14b"]


async def test_check_ollama_unreachable_reports_error_not_silent_pass(monkeypatch):
    monkeypatch.setattr(
        health.httpx, "AsyncClient", lambda timeout=5: _FakeAsyncClient(error=ConnectionError("refused"))
    )

    result = await health._check_ollama()

    assert result["reachable"] is False
    assert "error" in result


async def test_check_hosted_provider_without_key_is_unreachable(monkeypatch):
    monkeypatch.setattr(settings, "GROQ_API_KEY", None)

    result = await health._check_hosted_provider("openai-compatible")

    assert result["reachable"] is False


async def test_check_hosted_provider_does_a_real_call_not_just_key_presence(monkeypatch):
    # A configured-but-invalid key must NOT be reported as reachable —
    # this is a live call, not just "is GROQ_API_KEY set".
    monkeypatch.setattr(settings, "GROQ_API_KEY", "invalid-key")
    monkeypatch.setattr(
        health.httpx,
        "AsyncClient",
        lambda timeout=5: _FakeAsyncClient(error=Exception("401 Unauthorized")),
    )

    result = await health._check_hosted_provider("openai-compatible")

    assert result["reachable"] is False
    assert "error" in result


async def test_check_hosted_provider_reachable_on_success(monkeypatch):
    monkeypatch.setattr(settings, "GROQ_API_KEY", "valid-key")
    response = _FakeResponse({"data": []})
    monkeypatch.setattr(health.httpx, "AsyncClient", lambda timeout=5: _FakeAsyncClient(response=response))

    result = await health._check_hosted_provider("openai-compatible")

    assert result["reachable"] is True


async def test_check_brev_without_config_is_unreachable(monkeypatch):
    monkeypatch.setattr(settings, "BREV_LLM_BASE_URL", "")
    monkeypatch.setattr(settings, "BREV_LLM_API_KEY", None)

    result = await health._check_brev()

    assert result["reachable"] is False


async def test_check_brev_reachable_on_success(monkeypatch):
    monkeypatch.setattr(settings, "BREV_LLM_BASE_URL", "http://host.docker.internal:8001/v1")
    monkeypatch.setattr(settings, "BREV_LLM_API_KEY", "super-secret-key")
    response = _FakeResponse({"data": []})
    monkeypatch.setattr(health.httpx, "AsyncClient", lambda timeout=5: _FakeAsyncClient(response=response))

    result = await health._check_brev()

    assert result["reachable"] is True


async def test_check_hermes_without_base_url_is_unreachable(monkeypatch):
    monkeypatch.setattr(settings, "HERMES_BASE_URL", "")

    result = await health._check_hermes()

    assert result["reachable"] is False


async def test_check_hermes_reachable_on_success(monkeypatch):
    monkeypatch.setattr(settings, "HERMES_BASE_URL", "http://hermes:8642/v1")
    monkeypatch.setattr(settings, "HERMES_API_KEY", "hermes-secret")
    response = _FakeResponse({"data": []})
    monkeypatch.setattr(health.httpx, "AsyncClient", lambda timeout=5: _FakeAsyncClient(response=response))

    result = await health._check_hermes()

    assert result["reachable"] is True


class TestLlmHealthEndpoint:
    """GET /health/llm's brev x fallback matrix (FR-AI-05, FR-AI-11)."""

    def _no_qdrant_check(self, monkeypatch):
        monkeypatch.setattr(health, "_check_qdrant", lambda: _ok({"reachable": True}))
        monkeypatch.setattr(health, "_check_hermes", lambda: _ok({"reachable": False, "error": "not configured"}))
        monkeypatch.setattr(health, "_check_embeddings", lambda: _ok({"provider": "ollama", "model": "bge-m3"}))
        monkeypatch.setattr(health.LawGraph, "health", lambda: _ok({"configured": True, "reachable": True, "schema_ready": True}))

    async def test_brev_up_reports_active_brev(self, monkeypatch):
        monkeypatch.setattr(settings, "LLM_PROVIDER", "brev")
        monkeypatch.setattr(settings, "LLM_FALLBACK_PROVIDER", "ollama")
        monkeypatch.setattr(settings, "BREV_LLM_MODEL", "qwen3.8-27b")
        monkeypatch.setattr(settings, "BREV_LLM_BASE_URL", "http://host.docker.internal:8001/v1")
        monkeypatch.setattr(settings, "BREV_LLM_API_KEY", "super-secret-key")
        self._no_qdrant_check(monkeypatch)
        monkeypatch.setattr(health, "_check_provider", lambda p: _ok({"reachable": p == "brev"}))
        monkeypatch.setattr(settings, "HERMES_API_KEY", "hermes-secret-key")

        result = await health.llm_health()

        assert result["active"] == "brev"
        assert result["primary"]["reachable"] is True
        assert result["primary"]["model"] == "qwen3.8-27b"
        assert "hermes" in result
        assert "super-secret-key" not in str(result)
        assert "hermes-secret-key" not in str(result)

    async def test_brev_down_falls_back_to_ollama(self, monkeypatch):
        monkeypatch.setattr(settings, "LLM_PROVIDER", "brev")
        monkeypatch.setattr(settings, "LLM_FALLBACK_PROVIDER", "ollama")
        self._no_qdrant_check(monkeypatch)

        async def _check(provider):
            if provider == "brev":
                return {"reachable": False, "error": "connection refused"}
            return {"reachable": True, "missing_models": []}

        monkeypatch.setattr(health, "_check_provider", _check)

        result = await health.llm_health()

        assert result["primary"]["reachable"] is False
        assert result["fallback"]["provider"] == "ollama"
        assert result["fallback"]["reachable"] is True
        assert result["active"] == "ollama"

    async def test_no_fallback_configured_reports_no_active_when_primary_down(self, monkeypatch):
        monkeypatch.setattr(settings, "LLM_PROVIDER", "brev")
        monkeypatch.setattr(settings, "LLM_FALLBACK_PROVIDER", "none")
        self._no_qdrant_check(monkeypatch)
        monkeypatch.setattr(health, "_check_provider", lambda p: _ok({"reachable": False, "error": "down"}))

        result = await health.llm_health()

        assert result["fallback"]["provider"] is None
        assert result["active"] is None

    async def test_ollama_primary_has_no_fallback_check(self, monkeypatch):
        monkeypatch.setattr(settings, "LLM_PROVIDER", "ollama")
        monkeypatch.setattr(settings, "LLM_FALLBACK_PROVIDER", "ollama")
        self._no_qdrant_check(monkeypatch)
        calls = []

        async def _check(provider):
            calls.append(provider)
            return {"reachable": True, "missing_models": []}

        monkeypatch.setattr(health, "_check_provider", _check)

        result = await health.llm_health()

        assert calls == ["ollama"]  # never re-checked as its own fallback
        assert result["active"] == "ollama"


async def _ok(value: dict) -> dict:
    return value


class TestEmbeddingsHealth:
    """FR-LAW-01: /health/llm reports the bge-m3 embedder and reranker."""

    async def test_brev_reports_each_pooling_server_without_the_key(self, monkeypatch):
        monkeypatch.setattr(settings, "EMBED_PROVIDER", "brev")
        monkeypatch.setattr(settings, "BREV_LLM_API_KEY", "super-secret-key")
        monkeypatch.setattr(settings, "EMBED_DENSE_URL", "http://dense")
        monkeypatch.setattr(settings, "EMBED_SPARSE_URL", "http://sparse")
        monkeypatch.setattr(settings, "RERANK_URL", "http://rerank")

        async def check(url):
            return {"reachable": url != "http://sparse", "host": url}

        monkeypatch.setattr(health, "_check_vllm_server", check)
        result = await health._check_embeddings()

        assert result["provider"] == "brev"
        assert result["dense"]["reachable"] is True
        assert result["sparse"]["reachable"] is False
        assert result["reranker"]["reachable"] is True and result["reranker"]["model"] == settings.RERANK_MODEL
        assert "super-secret-key" not in str(result)

    async def test_vllm_server_down_is_reported_as_unreachable(self, monkeypatch):
        monkeypatch.setattr(
            health.httpx, "AsyncClient", lambda timeout=5: _FakeAsyncClient(error=ConnectionError("refused"))
        )
        result = await health._check_vllm_server("http://dense")
        assert result == {"reachable": False, "host": "http://dense", "error": "refused"}

    async def test_ollama_reports_dense_only_and_missing_model(self, monkeypatch):
        monkeypatch.setattr(settings, "EMBED_PROVIDER", "ollama")
        monkeypatch.setattr(settings, "OLLAMA_EMBED_MODEL", "bge-m3")
        monkeypatch.setattr(health, "_check_ollama", lambda: _ok({"reachable": True, "models_available": ["qwen3:14b"]}))

        result = await health._check_embeddings()

        assert result["dense"]["reachable"] is False and "not pulled" in result["dense"]["error"]
        assert result["sparse"]["reachable"] is False
        assert result["reranker"]["reachable"] is False

    async def test_ollama_with_bge_m3_pulled_is_reachable(self, monkeypatch):
        monkeypatch.setattr(settings, "EMBED_PROVIDER", "ollama")
        monkeypatch.setattr(settings, "OLLAMA_EMBED_MODEL", "bge-m3")
        monkeypatch.setattr(health, "_check_ollama", lambda: _ok({"reachable": True, "models_available": ["bge-m3:latest"]}))
        result = await health._check_embeddings()
        assert result["dense"] == {"reachable": True, "host": settings.OLLAMA_BASE_URL}


class TestGraphHealth:
    """FR-LAW-03 (#23): the law graph's reachability is in /health/graph and /health/llm."""

    async def test_graph_endpoint_and_llm_health_report_neo4j(self, monkeypatch):
        status = {"configured": True, "reachable": False, "error": "ServiceUnavailable"}
        monkeypatch.setattr(health.LawGraph, "health", lambda: _ok(status))
        monkeypatch.setattr(health, "_check_qdrant", lambda: _ok({"reachable": True}))
        monkeypatch.setattr(health, "_check_hermes", lambda: _ok({"reachable": False}))
        monkeypatch.setattr(health, "_check_embeddings", lambda: _ok({"provider": "ollama", "model": "bge-m3"}))
        monkeypatch.setattr(health, "_check_provider", lambda p: _ok({"reachable": True}))
        assert await health.graph_health() == status
        assert (await health.llm_health())["graph"] == status

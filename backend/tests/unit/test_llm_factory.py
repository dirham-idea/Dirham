"""services/llm.py's get_model() factory (FR-AI-02, FR-AI-11)."""
import pytest
from agno.models.ollama import Ollama
from agno.models.openai.like import OpenAILike

from app.config import settings
from app.exceptions import LLMUnavailable
from app.services import llm as llm_service


def test_brev_builds_openai_like_with_base_url_and_model(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "brev")
    monkeypatch.setattr(settings, "BREV_LLM_BASE_URL", "http://host.docker.internal:8001/v1")
    monkeypatch.setattr(settings, "BREV_LLM_API_KEY", "secret-key")
    monkeypatch.setattr(settings, "BREV_LLM_MODEL", "qwen3.8-27b")

    model = llm_service.get_model("primary")

    assert isinstance(model, OpenAILike)
    assert model.id == "qwen3.8-27b"
    assert model.base_url == "http://host.docker.internal:8001/v1"
    assert model.api_key == "secret-key"


def test_brev_missing_config_raises_llm_unavailable(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "brev")
    monkeypatch.setattr(settings, "BREV_LLM_BASE_URL", "http://host.docker.internal:8001/v1")
    monkeypatch.setattr(settings, "BREV_LLM_API_KEY", None)

    with pytest.raises(LLMUnavailable):
        llm_service.get_model("primary")


def test_reasoning_off_disables_thinking_and_zeroes_presence_penalty(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "brev")
    monkeypatch.setattr(settings, "BREV_LLM_BASE_URL", "http://x/v1")
    monkeypatch.setattr(settings, "BREV_LLM_API_KEY", "k")

    model = llm_service.get_model("primary", reasoning="off")

    assert model.presence_penalty == 0
    assert model.extra_body["chat_template_kwargs"] == {"enable_thinking": False}


def test_reasoning_medium_enables_thinking_with_effort(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "brev")
    monkeypatch.setattr(settings, "BREV_LLM_BASE_URL", "http://x/v1")
    monkeypatch.setattr(settings, "BREV_LLM_API_KEY", "k")

    model = llm_service.get_model("primary", reasoning="medium")

    assert model.temperature == 1.0
    assert model.extra_body["chat_template_kwargs"] == {
        "enable_thinking": True,
        "reasoning_effort": "medium",
    }
    assert model.extra_body["top_k"] == 20


def test_thinking_calls_carry_the_budget_for_their_level(monkeypatch):
    monkeypatch.setattr(settings, "BREV_THINKING_BUDGET_LOW", 1000)
    monkeypatch.setattr(settings, "BREV_THINKING_BUDGET_XHIGH", 9000)

    assert llm_service.reasoning_sampling("low")["extra_body"]["thinking_token_budget"] == 1000
    assert llm_service.reasoning_sampling("xhigh")["extra_body"]["thinking_token_budget"] == 9000


def test_zero_budget_leaves_thinking_uncapped(monkeypatch):
    monkeypatch.setattr(settings, "BREV_THINKING_BUDGET_MEDIUM", 0)

    assert "thinking_token_budget" not in llm_service.reasoning_sampling("medium")["extra_body"]


def test_reasoning_off_sends_no_budget():
    assert "thinking_token_budget" not in llm_service.reasoning_sampling("off")["extra_body"]


def test_openai_compatible_uses_openai_like(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "openai-compatible")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "k")
    monkeypatch.setattr(settings, "GROQ_MODEL", "some-model")
    monkeypatch.setattr(settings, "GROQ_BASE_URL", "https://api.groq.com/openai/v1")

    model = llm_service.get_model("primary")

    assert isinstance(model, OpenAILike)
    assert model.id == "some-model"


def test_ollama_unaffected_by_reasoning(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "ollama")

    model = llm_service.get_model("primary", reasoning="xhigh")

    assert isinstance(model, Ollama)
    assert model.request_params == {"think": False}


class TestAgentModelKwargs:
    """agent_model_kwargs (FR-AI-11): every Agent(...) call site's fallback wiring."""

    def _reset_probe_cache(self, monkeypatch):
        monkeypatch.setitem(llm_service._brev_probe_cache, "reachable", None)
        monkeypatch.setitem(llm_service._brev_probe_cache, "checked_at", 0.0)

    def test_brev_with_ollama_fallback_includes_fallback_config(self, monkeypatch):
        self._reset_probe_cache(monkeypatch)
        monkeypatch.setattr(settings, "LLM_PROVIDER", "brev")
        monkeypatch.setattr(settings, "LLM_FALLBACK_PROVIDER", "ollama")
        monkeypatch.setattr(settings, "BREV_LLM_BASE_URL", "http://x/v1")
        monkeypatch.setattr(settings, "BREV_LLM_API_KEY", "k")
        monkeypatch.setattr(llm_service, "_probe_brev_reachable", lambda: True)

        kwargs = llm_service.agent_model_kwargs("primary")

        assert isinstance(kwargs["model"], OpenAILike)
        fallback = kwargs["fallback_config"]
        assert len(fallback.on_error) == 1
        assert isinstance(fallback.on_error[0], Ollama)

    def test_fallback_none_means_no_fallback_config(self, monkeypatch):
        monkeypatch.setattr(settings, "LLM_PROVIDER", "brev")
        monkeypatch.setattr(settings, "LLM_FALLBACK_PROVIDER", "none")
        monkeypatch.setattr(settings, "BREV_LLM_BASE_URL", "http://x/v1")
        monkeypatch.setattr(settings, "BREV_LLM_API_KEY", "k")

        kwargs = llm_service.agent_model_kwargs("primary")

        assert "fallback_config" not in kwargs

    def test_ollama_primary_never_gets_a_fallback_config(self, monkeypatch):
        monkeypatch.setattr(settings, "LLM_PROVIDER", "ollama")
        monkeypatch.setattr(settings, "LLM_FALLBACK_PROVIDER", "ollama")

        kwargs = llm_service.agent_model_kwargs("primary")

        assert "fallback_config" not in kwargs

    def test_cached_down_probe_uses_ollama_directly(self, monkeypatch):
        self._reset_probe_cache(monkeypatch)
        monkeypatch.setattr(settings, "LLM_PROVIDER", "brev")
        monkeypatch.setattr(settings, "LLM_FALLBACK_PROVIDER", "ollama")
        monkeypatch.setattr(settings, "BREV_LLM_BASE_URL", "http://x/v1")
        monkeypatch.setattr(settings, "BREV_LLM_API_KEY", "k")
        monkeypatch.setattr(llm_service, "_probe_brev_reachable", lambda: False)

        kwargs = llm_service.agent_model_kwargs("primary")

        assert isinstance(kwargs["model"], Ollama)
        assert "fallback_config" not in kwargs

    def test_probe_cache_expires_after_ttl(self, monkeypatch):
        self._reset_probe_cache(monkeypatch)
        monkeypatch.setattr(settings, "BREV_LLM_BASE_URL", "http://x/v1")
        monkeypatch.setattr(settings, "BREV_HEALTH_PROBE_TTL", 30)

        clock = {"t": 0.0}
        monkeypatch.setattr(llm_service, "_now", lambda: clock["t"])

        calls = {"n": 0}

        class _FakeResponse:
            status_code = 200

        def _fake_get(*args, **kwargs):
            calls["n"] += 1
            return _FakeResponse()

        monkeypatch.setattr(llm_service.httpx, "get", _fake_get)

        assert llm_service._probe_brev_reachable() is True
        assert llm_service._probe_brev_reachable() is True
        assert calls["n"] == 1  # second call served from cache

        clock["t"] = 31
        assert llm_service._probe_brev_reachable() is True
        assert calls["n"] == 2  # TTL expired, probed again


def test_structured_content_returns_the_parsed_schema():
    from types import SimpleNamespace

    from pydantic import BaseModel

    from app.services.llm import structured_content

    class Result(BaseModel):
        value: int

    parsed = Result(value=1)
    assert structured_content(SimpleNamespace(content=parsed), Result, "Agent") is parsed


def test_structured_content_raises_typed_error_on_unparsed_text():
    # agno returns the raw string when output doesn't parse into the schema;
    # it used to crash later as "'str' object has no attribute 'clauses'".
    from types import SimpleNamespace

    import pytest
    from pydantic import BaseModel

    from app.exceptions import LLMInvalidOutput
    from app.services.llm import structured_content

    class Result(BaseModel):
        value: int

    with pytest.raises(LLMInvalidOutput):
        structured_content(SimpleNamespace(content='{"value": '), Result, "Agent")
    with pytest.raises(LLMInvalidOutput):
        structured_content(SimpleNamespace(content=None), Result, "Agent")


def test_llm_call_timeout_uses_brev_ceiling_only_for_brev(monkeypatch):
    from app.config import settings
    from app.services.llm import llm_call_timeout

    monkeypatch.setattr(settings, "BREV_LLM_TIMEOUT", 300)
    monkeypatch.setattr(settings, "LLM_TIMEOUT", 150)
    monkeypatch.setattr(settings, "LLM_PROVIDER", "brev")
    assert llm_call_timeout() == 300
    monkeypatch.setattr(settings, "LLM_PROVIDER", "ollama")
    assert llm_call_timeout() == 150


def test_structured_content_surfaces_the_provider_error_on_errored_runs():
    # agno returns the provider's error text as content with status=ERROR
    # (seen live: Brev down, fallback Ollama model not pulled).
    from types import SimpleNamespace

    import pytest
    from agno.run.base import RunStatus
    from pydantic import BaseModel

    from app.exceptions import LLMUnavailable
    from app.services.llm import structured_content

    class Result(BaseModel):
        value: int

    errored = SimpleNamespace(content="model 'qwen3:14b' not found (status code: 404)", status=RunStatus.error)
    with pytest.raises(LLMUnavailable, match="qwen3:14b"):
        structured_content(errored, Result, "ClauseExtractor")


def test_openai_compatible_sends_the_call_sites_reasoning_effort(monkeypatch):
    from app.services import llm
    monkeypatch.setattr(llm.settings, "LLM_PROVIDER", "openai-compatible")
    monkeypatch.setattr(llm.settings, "GROQ_API_KEY", "k")
    monkeypatch.setattr(llm.settings, "GROQ_REASONING_EFFORT", True)
    # "off" must be sent as "none": unset, a reasoning model thinks anyway.
    assert llm.get_model("primary", "off").reasoning_effort == "none"
    assert llm.get_model("primary", "low").reasoning_effort == "low"
    assert llm.hosted_sampling("xhigh")["reasoning_effort"] == "high"


def test_openai_compatible_reasoning_effort_can_be_turned_off(monkeypatch):
    from app.services import llm
    monkeypatch.setattr(llm.settings, "LLM_PROVIDER", "openai-compatible")
    monkeypatch.setattr(llm.settings, "GROQ_API_KEY", "k")
    monkeypatch.setattr(llm.settings, "GROQ_REASONING_EFFORT", False)
    assert llm.get_model("primary", "off").reasoning_effort is None
    assert "reasoning_effort" not in llm.hosted_sampling("off")


def test_fast_role_uses_groq_fast_model_when_set(monkeypatch):
    from app.services import llm
    monkeypatch.setattr(llm.settings, "LLM_PROVIDER", "openai-compatible")
    monkeypatch.setattr(llm.settings, "GROQ_API_KEY", "k")
    monkeypatch.setattr(llm.settings, "GROQ_MODEL", "big")
    monkeypatch.setattr(llm.settings, "GROQ_FAST_MODEL", None)
    assert llm.get_model("fast").id == "big"
    monkeypatch.setattr(llm.settings, "GROQ_FAST_MODEL", "small")
    assert llm.get_model("fast").id == "small"
    assert llm.get_model("primary").id == "big"

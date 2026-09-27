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

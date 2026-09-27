"""get_model() provider selection (FR-AI-02). No network calls — agno's
provider classes don't connect until an actual .run()/.chat() call."""

import pytest

from app.config import settings
from app.exceptions import LLMUnavailable
from app.services.llm import get_model


def test_ollama_primary_and_fast_pick_different_models(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "ollama")

    primary = get_model("primary")
    fast = get_model("fast")

    assert primary.id == settings.OLLAMA_MODEL
    assert fast.id == settings.SUGGESTIONS_OLLAMA_MODEL
    assert primary.host == settings.OLLAMA_BASE_URL
    # Uniformly applied now — was previously missing on the segmenter (FR-AI-06).
    assert primary.request_params == {"think": False}
    assert fast.request_params == {"think": False}


def test_openai_compatible_uses_groq_config(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "openai-compatible")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-key")

    model = get_model()

    assert model.id == settings.GROQ_MODEL
    assert model.api_key == "test-key"
    assert model.base_url == settings.GROQ_BASE_URL


def test_openai_compatible_without_key_raises_llm_unavailable(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "openai-compatible")
    monkeypatch.setattr(settings, "GROQ_API_KEY", None)

    with pytest.raises(LLMUnavailable):
        get_model()


def test_anthropic_without_key_raises_llm_unavailable(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "anthropic")
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", None)

    with pytest.raises(LLMUnavailable):
        get_model()


def test_unsupported_provider_raises_llm_unavailable(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "made-up-provider")

    with pytest.raises(LLMUnavailable):
        get_model()

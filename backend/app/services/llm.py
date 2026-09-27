"""Single factory for every agno model. No agent should construct
Ollama(...)/OpenAIChat(...)/etc. directly — route through get_model()
so LLM_PROVIDER is actually honored (PRD FR-AI-02, #27)."""

import asyncio
from typing import Literal

import httpx
from agno.models.anthropic import Claude
from agno.models.base import Model
from agno.models.google import Gemini
from agno.models.ollama import Ollama
from agno.models.openai import OpenAIChat

from app.config import settings
from app.exceptions import HTTPBaseException, LLMInvalidOutput, LLMTimeout, LLMUnavailable

# "primary" = heavier model (extraction, compliance); "fast" = lighter,
# latency-sensitive model (suggestions, classification). Only Ollama
# distinguishes the two today (OLLAMA_MODEL vs SUGGESTIONS_OLLAMA_MODEL);
# hosted providers use one configured model for both roles for now.
Role = Literal["primary", "fast"]


def get_model(role: Role = "primary") -> Model:
    provider = settings.LLM_PROVIDER.lower()

    if provider == "ollama":
        model_id = settings.OLLAMA_MODEL if role == "primary" else settings.SUGGESTIONS_OLLAMA_MODEL
        return Ollama(
            id=model_id,
            host=settings.OLLAMA_BASE_URL,
            timeout=settings.LLM_TIMEOUT,
            # Qwen3 defaults to an extended "thinking" pass before answering,
            # which repeatedly pushed agents past their timeout. Applied
            # uniformly here instead of per call site (segmenter used to
            # miss it — FR-AI-06).
            request_params={"think": False},
        )

    if provider == "openai-compatible":
        # Groq, vLLM, LM Studio, OpenRouter, etc. — anything speaking the
        # OpenAI chat-completions wire format behind a custom base_url.
        if not settings.GROQ_API_KEY:
            raise LLMUnavailable("LLM_PROVIDER=openai-compatible but GROQ_API_KEY is not configured")
        return OpenAIChat(
            id=settings.GROQ_MODEL,
            api_key=settings.GROQ_API_KEY,
            base_url=settings.GROQ_BASE_URL,
            timeout=settings.LLM_TIMEOUT,
        )

    if provider == "openai":
        if not settings.OPENAI_API_KEY:
            raise LLMUnavailable("LLM_PROVIDER=openai but OPENAI_API_KEY is not configured")
        return OpenAIChat(id=settings.OPENAI_MODEL, api_key=settings.OPENAI_API_KEY, timeout=settings.LLM_TIMEOUT)

    if provider == "anthropic":
        if not settings.ANTHROPIC_API_KEY:
            raise LLMUnavailable("LLM_PROVIDER=anthropic but ANTHROPIC_API_KEY is not configured")
        return Claude(id=settings.ANTHROPIC_MODEL, api_key=settings.ANTHROPIC_API_KEY, timeout=settings.LLM_TIMEOUT)

    if provider == "google":
        if not settings.GOOGLE_API_KEY:
            raise LLMUnavailable("LLM_PROVIDER=google but GOOGLE_API_KEY is not configured")
        return Gemini(id=settings.GOOGLE_MODEL, api_key=settings.GOOGLE_API_KEY, timeout=settings.LLM_TIMEOUT)

    raise LLMUnavailable(f"Unsupported LLM_PROVIDER '{provider}'")


def classify_llm_error(exc: Exception) -> HTTPBaseException:
    """Map a raw exception from an agent/client call to a typed LLM error
    (FR-AI-04) instead of letting callers swallow it into a fake result."""
    if isinstance(exc, HTTPBaseException):
        return exc
    if isinstance(exc, (httpx.TimeoutException, asyncio.TimeoutError, TimeoutError)):
        return LLMTimeout(str(exc) or "The LLM did not respond in time")
    if isinstance(exc, (httpx.ConnectError, httpx.NetworkError, ConnectionError)):
        return LLMUnavailable(str(exc) or "The LLM provider is unreachable")
    return LLMInvalidOutput(str(exc) or "The LLM returned output that could not be parsed")

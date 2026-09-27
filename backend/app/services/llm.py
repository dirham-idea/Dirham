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
from agno.models.openai.like import OpenAILike
from agno.models.openai import OpenAIChat

from app.config import settings
from app.exceptions import HTTPBaseException, LLMInvalidOutput, LLMTimeout, LLMUnavailable

# "primary" = heavier model (extraction, compliance); "fast" = lighter,
# latency-sensitive model (suggestions, classification). Only Ollama
# distinguishes the two today (OLLAMA_MODEL vs SUGGESTIONS_OLLAMA_MODEL);
# hosted providers use one configured model for both roles for now.
Role = Literal["primary", "fast"]
# Per-call reasoning effort forwarded to Qwen3.8's chat template
# (services/llm.py's get_model callers each pick one for their call site —
# see settings.LLM_REASONING_* — FR-AI-11). Ignored by every non-Brev
# provider.
Reasoning = Literal["off", "low", "medium", "xhigh"]


def _ollama_model(role: Role) -> Ollama:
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


def _reasoning_sampling(reasoning: Reasoning) -> dict:
    """Qwen3.8's own recommended sampling per mode (vLLM recipe) — thinking
    calls need a much higher temperature/top_p than non-thinking ones, and
    Qwen's suggested presence_penalty (1.5) hurts our verbatim clause
    copying, so non-thinking calls get 0 instead."""
    if reasoning == "off":
        return {
            "temperature": settings.LLM_TEMPERATURE,
            "top_p": 0.8,
            "presence_penalty": 0,
            "extra_body": {"chat_template_kwargs": {"enable_thinking": False}},
        }
    return {
        "temperature": 1.0,
        "top_p": 0.95,
        "extra_body": {
            "chat_template_kwargs": {"enable_thinking": True, "reasoning_effort": reasoning},
            "top_k": 20,
        },
    }


def _brev_model(reasoning: Reasoning) -> OpenAILike:
    if not settings.BREV_LLM_BASE_URL or not settings.BREV_LLM_API_KEY:
        raise LLMUnavailable("LLM_PROVIDER=brev but BREV_LLM_BASE_URL/BREV_LLM_API_KEY are not configured")
    return OpenAILike(
        id=settings.BREV_LLM_MODEL,
        api_key=settings.BREV_LLM_API_KEY,
        base_url=settings.BREV_LLM_BASE_URL,
        timeout=settings.BREV_LLM_TIMEOUT,
        **_reasoning_sampling(reasoning),
    )


def get_model(role: Role = "primary", reasoning: Reasoning = "off") -> Model:
    provider = settings.LLM_PROVIDER.lower()

    if provider == "ollama":
        return _ollama_model(role)

    if provider == "brev":
        return _brev_model(reasoning)

    if provider == "openai-compatible":
        # Groq, vLLM, LM Studio, OpenRouter, etc. — anything speaking the
        # OpenAI chat-completions wire format behind a custom base_url.
        # OpenAILike (not OpenAIChat) because OpenAIChat maps the "system"
        # role to "developer", which non-OpenAI templates (e.g. vLLM's
        # Qwen template) don't expect.
        if not settings.GROQ_API_KEY:
            raise LLMUnavailable("LLM_PROVIDER=openai-compatible but GROQ_API_KEY is not configured")
        return OpenAILike(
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

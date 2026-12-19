"""Single factory for every agno model. No agent should construct
Ollama(...)/OpenAIChat(...)/etc. directly — route through get_model()
so LLM_PROVIDER is actually honored (PRD FR-AI-02, #27)."""

import asyncio
import time
from typing import Any, Literal, Optional

import httpx
from agno.models.anthropic import Claude
from agno.models.base import Model
from agno.models.fallback import FallbackConfig
from agno.models.google import Gemini
from agno.models.ollama import Ollama
from agno.models.openai.like import OpenAILike
from agno.models.openai import OpenAIChat

from app.config import settings
from app.exceptions import HTTPBaseException, LLMInvalidOutput, LLMTimeout, LLMUnavailable
from app.logger import logger

# Swapped out in tests so the probe TTL can be exercised without real time
# passing.
_now = time.monotonic

# "primary" = heavier model (extraction, compliance); "fast" = lighter,
# latency-sensitive model (suggestions, classification). Only Ollama
# distinguishes the two today (OLLAMA_MODEL vs SUGGESTIONS_OLLAMA_MODEL);
# hosted providers use one configured model for both roles for now.
Role = Literal["primary", "fast", "live"]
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
        # A short connect limit apart from the long read one: where no
        # Ollama runs (the VPS, as Brev's fallback) a dropped SYN otherwise
        # held every call for the whole LLM_TIMEOUT, and an upload waited
        # minutes for nothing. A reachable Ollama still gets the full time.
        timeout=httpx.Timeout(settings.LLM_TIMEOUT, connect=settings.LLM_CONNECT_TIMEOUT),
        # Qwen3 defaults to an extended "thinking" pass before answering,
        # which repeatedly pushed agents past their timeout. Applied
        # uniformly here instead of per call site (segmenter used to
        # miss it — FR-AI-06).
        request_params={"think": False},
        # Explicit, or a long prompt is cut without an error (#45).
        options={"num_ctx": settings.OLLAMA_NUM_CTX},
    )


def reasoning_sampling(reasoning: Reasoning) -> dict:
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
    extra_body = {
        "chat_template_kwargs": {"enable_thinking": True, "reasoning_effort": reasoning},
        "top_k": 20,
    }
    # At temperature 1.0 a thinking pass now and then loops: one law-review
    # call thought for ~5 minutes while its siblings took 30 s, and the whole
    # compliance job waited on it. vLLM's thinking_token_budget ends the
    # thinking at the cap and lets the model answer, so a loop costs at most
    # the budget. 0 leaves thinking uncapped.
    budget = thinking_budget(reasoning)
    if budget > 0:
        extra_body["thinking_token_budget"] = budget
    return {"temperature": 1.0, "top_p": 0.95, "extra_body": extra_body}


def thinking_budget(reasoning: Reasoning) -> int:
    return {
        "low": settings.BREV_THINKING_BUDGET_LOW,
        "medium": settings.BREV_THINKING_BUDGET_MEDIUM,
        "xhigh": settings.BREV_THINKING_BUDGET_XHIGH,
    }.get(reasoning, 0)


def _brev_model(reasoning: Reasoning) -> OpenAILike:
    if not settings.BREV_LLM_BASE_URL or not settings.BREV_LLM_API_KEY:
        raise LLMUnavailable("LLM_PROVIDER=brev but BREV_LLM_BASE_URL/BREV_LLM_API_KEY are not configured")
    return OpenAILike(
        id=settings.BREV_LLM_MODEL,
        api_key=settings.BREV_LLM_API_KEY,
        base_url=settings.BREV_LLM_BASE_URL,
        timeout=settings.BREV_LLM_TIMEOUT,
        **reasoning_sampling(reasoning),
    )


# LLM_REASONING_* -> the OpenAI-style `reasoning_effort` an openai-compatible
# gateway understands. "off" must really be off: left unset, a reasoning
# model (e.g. Muse Spark on the Vercel AI Gateway) thinks at medium effort on
# every call, which made the small "off" calls of an upload take ~50 s each.
_REASONING_EFFORT = {"off": "none", "low": "low", "medium": "medium", "xhigh": "high"}


def hosted_reasoning_effort(reasoning: Reasoning) -> Optional[str]:
    if not settings.GROQ_REASONING_EFFORT:
        return None
    return _REASONING_EFFORT.get(reasoning, "none")


def hosted_sampling(reasoning: Reasoning) -> dict:
    """Request kwargs for a raw openai.AsyncOpenAI call on openai-compatible
    (the streaming call sites that don't go through agno)."""
    effort = hosted_reasoning_effort(reasoning)
    return {"temperature": settings.LLM_TEMPERATURE, **({"reasoning_effort": effort} if effort else {})}


def hosted_model_id(role: Role) -> str:
    """openai-compatible model for a role: GROQ_FAST_MODEL for "fast" when set;
    LIVE_LLM_MODEL for the lawyer app's live interview reader, which runs every
    few seconds mid-conversation (else it falls back like "fast")."""
    if role == "live" and settings.LIVE_LLM_MODEL:
        return settings.LIVE_LLM_MODEL
    if role in ("fast", "live") and settings.GROQ_FAST_MODEL:
        return settings.GROQ_FAST_MODEL
    return settings.GROQ_MODEL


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
            id=hosted_model_id(role),
            api_key=settings.GROQ_API_KEY,
            base_url=settings.GROQ_BASE_URL,
            timeout=settings.LLM_TIMEOUT,
            reasoning_effort=hosted_reasoning_effort(reasoning),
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


# Cached across calls so a known-down Brev doesn't pay a fresh connect
# timeout on every single agent call — refreshed every BREV_HEALTH_PROBE_TTL
# seconds (FR-AI-11).
_brev_probe_cache: dict[str, Any] = {"reachable": None, "checked_at": 0.0}


def _probe_brev_reachable() -> bool:
    cached, checked_at = _brev_probe_cache["reachable"], _brev_probe_cache["checked_at"]
    if cached is not None and _now() - checked_at < settings.BREV_HEALTH_PROBE_TTL:
        return cached

    reachable = False
    if settings.BREV_LLM_BASE_URL:
        try:
            resp = httpx.get(f"{settings.BREV_LLM_BASE_URL}/models", timeout=2.0)
            # Any HTTP response (even 401 with no/bad key) means the server
            # itself is up — only a connection failure means "unreachable".
            reachable = resp.status_code < 500
        except Exception:
            reachable = False

    _brev_probe_cache["reachable"] = reachable
    _brev_probe_cache["checked_at"] = _now()
    return reachable


def _log_fallback_switch(primary_model_id: str, fallback_model_id: str, error: Exception) -> None:
    logger.warning(
        f"[llm] falling back from '{primary_model_id}' to '{fallback_model_id}' after error: {error}"
    )


def agent_model_kwargs(role: Role = "primary", reasoning: Reasoning = "off") -> dict:
    """
    Every Agent(...) call site spreads this in (`**agent_model_kwargs(...)`)
    instead of passing `model=get_model(...)` directly, so automatic
    fallback (FR-AI-11) is applied uniformly rather than per call site.

    When LLM_PROVIDER=brev and a cached probe already knows Brev is down,
    skips straight to Ollama as the primary model (no fallback_config
    needed — there's nothing left to fall back from) instead of paying a
    per-call connect timeout against a Brev that's already known dead.
    """
    provider = settings.LLM_PROVIDER.lower()
    fallback_provider = settings.LLM_FALLBACK_PROVIDER.lower()

    if provider == "brev" and fallback_provider == "ollama" and not _probe_brev_reachable():
        logger.warning("[llm] Brev reachability probe failed — using Ollama directly for this call")
        return {"model": _ollama_model(role)}

    model = get_model(role, reasoning)

    if fallback_provider == "ollama" and provider != "ollama":
        return {
            "model": model,
            "fallback_config": FallbackConfig(on_error=[_ollama_model(role)], callback=_log_fallback_switch),
        }

    return {"model": model}


def llm_call_timeout() -> int:
    """Per-call ceiling for the active provider — Brev's thinking calls get
    their own, longer BREV_LLM_TIMEOUT; everything else uses LLM_TIMEOUT."""
    return settings.BREV_LLM_TIMEOUT if settings.LLM_PROVIDER.lower() == "brev" else settings.LLM_TIMEOUT


def llm_parallel_calls() -> int:
    """LLM calls one job may have in flight. A local Ollama runs one model
    on one machine, where parallel calls only queue (and overheated it);
    Brev's vLLM and the hosted APIs batch them, so calls made one by one
    leave them idle."""
    if settings.LLM_PARALLEL_CALLS > 0:
        return settings.LLM_PARALLEL_CALLS
    return 1 if settings.LLM_PROVIDER.lower() == "ollama" else 4


def compliance_job_concurrency() -> int:
    """Compliance checks the worker runs at once (same reasoning as above)."""
    if settings.COMPLIANCE_JOB_CONCURRENCY > 0:
        return settings.COMPLIANCE_JOB_CONCURRENCY
    return 1 if settings.LLM_PROVIDER.lower() == "ollama" else 3


def structured_content(response: Any, schema: type, agent_name: str) -> Any:
    """agno returns the raw text instead of a `schema` instance when the
    model's output doesn't parse into `output_schema` (truncated or
    malformed JSON). Callers used to pass that string on, and it crashed
    later as "'str' object has no attribute 'clauses'" — raise the typed
    error here instead (FR-AI-04, NFR-01)."""
    content = getattr(response, "content", None)
    if isinstance(content, schema):
        return content
    # agno doesn't raise when the provider itself fails (e.g. Ollama's
    # "model 'qwen3:14b' not found (status code: 404)"): it marks the run
    # ERROR and puts the provider's message in `content`. Surface that real
    # cause instead of a misleading "doesn't match the schema".
    if str(getattr(getattr(response, "status", None), "value", "")).upper() == "ERROR":
        logger.error(f"[{agent_name}] model call failed: {content}")
        raise LLMUnavailable(f"{agent_name}: {content or 'the model call failed'}")
    logger.error(f"[{agent_name}] output did not match {schema.__name__} (got {type(content).__name__})")
    raise LLMInvalidOutput(f"{agent_name} returned output that doesn't match {schema.__name__}")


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

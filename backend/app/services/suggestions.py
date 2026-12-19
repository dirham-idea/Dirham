import json
import time
from typing import AsyncIterator, List, Literal, Optional, Union

import ollama
import openai
from agno.agent import Agent
from pydantic import BaseModel, Field, ValidationError

from app.config import settings
from app.exceptions import LLMUnavailable
from app.logger import logger
from app.services.llm import (
    agent_model_kwargs, classify_llm_error, hosted_model_id, hosted_sampling, reasoning_sampling, structured_content,
)


class SuggestionTag(BaseModel):
    """Tag for categorizing suggestions"""
    name: str = Field(description="Tag name (e.g., 'payment-terms', 'data-privacy', 'termination')")


class ClauseSuggestion(BaseModel):
    """AI-generated clause suggestion"""
    title: str = Field(description="Short, descriptive title for the suggestion")
    action: Literal["add", "modify", "clarify", "strengthen", "remove"] = Field(
        description="Action type"
    )
    tags: List[SuggestionTag] = Field(default_factory=list, description="Categorization tags")
    body: str = Field(description="Full text of the suggested clause or modification. keep within 400 characters")
    relevance_score: float = Field(ge=0.0, le=1.0, description="How relevant this suggestion is (0-1)")


class SuggestionsResponse(BaseModel):
    """Response containing multiple suggestions"""
    paragraph: Optional[str] = Field(None, description="Conversational paragraph response to user query")
    suggestions: List[ClauseSuggestion]


class StreamedParagraph(BaseModel):
    type: Literal["paragraph"] = "paragraph"
    text: str


class StreamedSuggestion(BaseModel):
    type: Literal["suggestion"] = "suggestion"
    suggestion: ClauseSuggestion


class StreamedError(BaseModel):
    type: Literal["error"] = "error"
    message: str


StreamItem = Union[StreamedParagraph, StreamedSuggestion, StreamedError]


SUGGESTION_GUIDELINES: List[str] = [
    "You are an expert legal contract advisor and clause writer.",
    "Your role is to analyze contract text and provide intelligent, actionable suggestions.",
    "",
    "CRITICAL: Provide a VARIETY of suggestion types. The `action` field must be exactly one of:",
    "'add' (missing clause, e.g. 'Add Data Privacy Clause', 'Add Indemnification Clause'),",
    "'modify' (change existing wording, e.g. 'Strengthen Liability Limits', 'Enhance Termination Rights'),",
    "'clarify' (vague language needs specifics, e.g. 'Clarify Payment Terms', 'Specify Force Majeure Exclusions'),",
    "'strengthen' (weak protection needs reinforcing), or 'remove' (redundant/conflicting clause).",
    "Never use any value other than these five for `action` — not 'improve', not 'consolidate', not 'split'.",
    "",
    "When analyzing contract text:",
    "- First, identify what clauses EXIST and what's MISSING",
    "- For existing clauses: suggest improvements, clarifications, or strengthen weak language",
    "- For missing clauses: suggest critical additions needed for legal protection",
    "- Consider both parties' interests and standard legal protections",
    "- Focus on commercially reasonable and commonly accepted terms",
    "",
    "Title Guidelines:",
    "- For NEW clauses: 'Add [Clause Name]' or 'Include [Clause Name]'",
    "- For MODIFICATIONS: 'Strengthen [Existing Clause]', 'Clarify [Issue]', 'Enhance [Aspect]', 'Specify [Detail]', 'Define [Term]'",
    "- For IMPROVEMENTS: 'Improve [Clause]', 'Refine [Language]', 'Expand [Section]'",
    "- Make titles specific and actionable (e.g., 'Strengthen Termination Rights', 'Clarify Payment Penalties', 'Add GDPR Compliance Clause')",
    "",
    "When a user query is provided:",
    "- Use it to guide your suggestions and answer specific questions",
    "- If the query asks for a specific type of clause, prioritize that",
    "- Provide context and reasoning for why the suggestion is valuable",
    "- Include a 'paragraph' field with a conversational 2-4 sentence response addressing their query",
    "",
    "For each suggestion:",
    "- title: A concise, action-oriented title showing the SUGGESTION TYPE (Add/Modify/Clarify/Strengthen/Improve/etc.)",
    "- tags: 1-3 relevant tags from: 'payment-terms', 'data-privacy', 'liability', 'termination', 'dispute-resolution', 'compliance', 'intellectual-property', 'confidentiality', 'indemnification', 'force-majeure', 'insurance', 'default', 'amendment'",
    "- body: The complete suggested clause text, improvement, or modification. keep within 400 characters",
    "- relevance_score: A score 0.0-1.0 indicating how relevant the suggestion is to the contract content",
    "",
    "Guidelines:",
    "- Return 3-5 high-quality suggestions with VARIETY in suggestion types",
    "- Mix additions, modifications, and improvements - don't just suggest additions",
    "- Prioritize suggestions with higher relevance scores",
    "- Be specific and actionable, not generic",
    "- Ensure suggested clauses are legally sound and practically implementable",
    "- Consider the industry context when applicable",
]


def create_suggestions_agent() -> Agent:
    """Create an AI agent for generating contract clause suggestions"""
    return Agent(
        name="ClauseSuggestionsAgent",
        **agent_model_kwargs("fast", settings.LLM_REASONING_SUGGESTIONS),
        instructions=SUGGESTION_GUIDELINES,
        stream=False,
        output_schema=SuggestionsResponse,
    )


def _build_prompt(content: str, query: Optional[str] = None) -> str:
    prompt = f"""Analyze the following contract text and provide intelligent clause suggestions.

Contracts in this application must be compliant with company policies and include basic required clauses such as liability, indemnification, confidentiality, and termination.

Your Task:
1. Read through the contract carefully
2. Identify existing clauses and their strengths/weaknesses
3. Identify missing critical clauses
4. Provide a MIXTURE of suggestions:
   - Adding missing clauses
   - Improving existing clauses
   - Clarifying vague language
   - Strengthening weak provisions

Contract Content:
{content}
"""

    if query:
        prompt += f"\n\nUser Query: [{query}]\n"
        prompt += "Provide a conversational paragraph response (2-4 sentences) that directly addresses the user's query above. Be helpful, professional, and specific to their contract."

    prompt += """
IMPORTANT: Provide variety in your suggestions. Don't just suggest additions. Consider:
- Modifying existing clauses for clarity
- Adding missing protections
- Strengthening weak language
- Specifying vague terms
- Enhancing incomplete provisions
- Removing redundant clauses
"""
    return prompt


def generate_suggestions(content: str, query: Optional[str] = None) -> SuggestionsResponse:
    """
    Generate AI-powered contract clause suggestions (single blocking call).

    Args:
        content: The contract text to analyze
        query: Optional user query to guide suggestions

    Returns:
        SuggestionsResponse containing a list of suggestions and optional paragraph response
    """
    agent = create_suggestions_agent()
    prompt = _build_prompt(content, query)
    prompt += '\nProvide your suggestions as a JSON object matching the specified format with variety in suggestion types.'

    started = time.monotonic()
    try:
        response = agent.run(prompt)
    except Exception as e:
        logger.error(f"[ClauseSuggestionsAgent] model={agent.model.id} failed after {time.monotonic() - started:.1f}s: {e}")
        # NFR-01: a broken agent must not look like "no suggestions found".
        raise classify_llm_error(e) from e
    logger.info(f"[ClauseSuggestionsAgent] model={agent.model.id} completed in {time.monotonic() - started:.1f}s")

    # output_schema=SuggestionsResponse: agno parses schema-constrained
    # output, but hands back raw text if it doesn't parse — never trust it.
    result: SuggestionsResponse = structured_content(response, SuggestionsResponse, "ClauseSuggestionsAgent")
    if not query and result.paragraph:
        # The model sometimes fills `paragraph` unprompted even when no
        # query was asked — observed as outright hallucinated, off-topic
        # text with nothing to do with the contract. Nothing should be
        # shown unless the writer actually asked something.
        result.paragraph = None
    return result


class _StreamNotStarted(Exception):
    """Raised by an OpenAI-compatible content stream that failed before it
    ever produced a token — the caller can safely retry on Ollama since
    nothing has reached the client yet. A failure that happens after tokens
    were already yielded instead surfaces as a StreamedError item, never a
    silent retry (which would duplicate output the caller already has)."""


def _build_ndjson_prompt(content: str, query: Optional[str]) -> str:
    prompt = _build_prompt(content, query)
    prompt += """
Output ONE JSON object per line (newline-delimited JSON / NDJSON) — nothing
else, no markdown code fences, no surrounding array or wrapper object.
"""
    if query:
        prompt += """
The FIRST line must be:
{"type": "paragraph", "text": "..."}
"""
    prompt += """
Every other line is exactly:
{"type": "suggestion", "suggestion": {"title": "...", "action": "add", "tags": [{"name": "tag"}], "body": "...", "relevance_score": 0.85}}

Emit 3-5 suggestion lines with variety in `action` values.
"""
    if not query:
        prompt += "\nDo not output a paragraph line — output ONLY suggestion lines.\n"
    return prompt


def _consume_line(buffer: str, query: Optional[str]) -> tuple[str, list[StreamItem], int]:
    """Splits every complete line out of `buffer`, parsing each one.
    Returns (remaining buffer, items to yield, dropped-line count)."""
    items: list[StreamItem] = []
    dropped_lines = 0
    while "\n" in buffer:
        line, buffer = buffer.split("\n", 1)
        line = line.strip()
        if not line:
            continue
        item, dropped = _parse_stream_line(line)
        dropped_lines += dropped
        if item and (query or item.type != "paragraph"):
            items.append(item)
    return buffer, items, dropped_lines


async def _stream_from_ollama(prompt: str, query: Optional[str]) -> AsyncIterator[StreamItem]:
    """Talks to the ollama package's raw client directly (for NDJSON
    streaming, which agno's output_schema doesn't support) rather than
    through get_model()."""
    client = ollama.AsyncClient(host=settings.OLLAMA_BASE_URL, timeout=settings.LLM_TIMEOUT)
    buffer = ""
    started = time.monotonic()
    dropped_lines = 0
    model_id = settings.SUGGESTIONS_OLLAMA_MODEL

    try:
        stream = await client.chat(
            model=model_id,
            messages=[
                {"role": "system", "content": "\n".join(SUGGESTION_GUIDELINES)},
                {"role": "user", "content": prompt},
            ],
            think=False,
            stream=True,
            # Same explicit context as every agent (services/llm.py, #45).
            options={"num_ctx": settings.OLLAMA_NUM_CTX},
        )

        async for chunk in stream:
            buffer, items, dropped = _consume_line(buffer + chunk["message"]["content"], query)
            dropped_lines += dropped
            for item in items:
                yield item

        tail = buffer.strip()
        if tail:
            item, dropped = _parse_stream_line(tail)
            dropped_lines += dropped
            if item and (query or item.type != "paragraph"):
                yield item

        if dropped_lines:
            logger.warning(f"[ClauseSuggestionsAgent] model={model_id} stream dropped {dropped_lines} malformed line(s)")
        logger.info(f"[ClauseSuggestionsAgent] model={model_id} stream completed in {time.monotonic() - started:.1f}s")

    except Exception as e:
        logger.error(f"[ClauseSuggestionsAgent] model={model_id} stream failed after {time.monotonic() - started:.1f}s: {e}")
        yield StreamedError(message=classify_llm_error(e).message)


def _openai_compatible_client_config(provider: str) -> tuple[str, str, str, int, dict]:
    """(base_url, api_key, model_id, timeout, sampling_kwargs) for the given
    provider — brev (Qwen3.8, per-call reasoning) or openai-compatible
    (Groq/vLLM/LM Studio/OpenRouter, plain temperature)."""
    if provider == "brev":
        if not settings.BREV_LLM_BASE_URL or not settings.BREV_LLM_API_KEY:
            raise LLMUnavailable("LLM_PROVIDER=brev but BREV_LLM_BASE_URL/BREV_LLM_API_KEY are not configured")
        return (
            settings.BREV_LLM_BASE_URL,
            settings.BREV_LLM_API_KEY,
            settings.BREV_LLM_MODEL,
            settings.BREV_LLM_TIMEOUT,
            reasoning_sampling(settings.LLM_REASONING_SUGGESTIONS),
        )
    if not settings.GROQ_API_KEY:
        raise LLMUnavailable("LLM_PROVIDER=openai-compatible but GROQ_API_KEY is not configured")
    return (
        settings.GROQ_BASE_URL,
        settings.GROQ_API_KEY,
        hosted_model_id("fast"),
        settings.LLM_TIMEOUT,
        hosted_sampling(settings.LLM_REASONING_SUGGESTIONS),
    )


async def _stream_from_openai_compatible(
    prompt: str, query: Optional[str], provider: str
) -> AsyncIterator[StreamItem]:
    try:
        base_url, api_key, model_id, timeout, sampling = _openai_compatible_client_config(provider)
    except LLMUnavailable as e:
        raise _StreamNotStarted() from e

    extra_body = sampling.pop("extra_body", None)
    client = openai.AsyncOpenAI(base_url=base_url, api_key=api_key, timeout=timeout)
    buffer = ""
    dropped_lines = 0
    started = time.monotonic()
    yielded_any = False

    try:
        stream = await client.chat.completions.create(
            model=model_id,
            messages=[
                {"role": "system", "content": "\n".join(SUGGESTION_GUIDELINES)},
                {"role": "user", "content": prompt},
            ],
            stream=True,
            extra_body=extra_body,
            **sampling,
        )

        async for chunk in stream:
            delta = chunk.choices[0].delta.content or ""
            if not delta:
                continue
            buffer, items, dropped = _consume_line(buffer + delta, query)
            dropped_lines += dropped
            for item in items:
                yielded_any = True
                yield item

        tail = buffer.strip()
        if tail:
            item, dropped = _parse_stream_line(tail)
            dropped_lines += dropped
            if item and (query or item.type != "paragraph"):
                yielded_any = True
                yield item

        if dropped_lines:
            logger.warning(f"[ClauseSuggestionsAgent] model={model_id} stream dropped {dropped_lines} malformed line(s)")
        logger.info(f"[ClauseSuggestionsAgent] model={model_id} stream completed in {time.monotonic() - started:.1f}s")

    except Exception as e:
        logger.error(f"[ClauseSuggestionsAgent] model={model_id} stream failed after {time.monotonic() - started:.1f}s: {e}")
        if not yielded_any:
            raise _StreamNotStarted() from e
        yield StreamedError(message=classify_llm_error(e).message)


async def stream_suggestions(
    content: str, query: Optional[str] = None
) -> AsyncIterator[StreamItem]:
    """
    Generate AI-powered contract clause suggestions, yielding each one as soon
    as it's ready instead of waiting for the entire batch.

    Rather than parsing a single large JSON object mid-stream (fragile —
    it's invalid JSON until the final closing brace arrives), the model is
    asked to emit newline-delimited JSON: one complete, independently
    parseable object per line. Each line is validated against the same
    schema as the non-streaming path (StreamedParagraph | StreamedSuggestion,
    wrapping the same Literal-constrained ClauseSuggestion), so one malformed
    line only drops that one suggestion rather than the whole response.

    LLM_PROVIDER=ollama streams via the ollama package directly. brev and
    openai-compatible stream via openai.AsyncOpenAI — a failure before any
    item was yielded falls back to the Ollama stream (FR-AI-11); a failure
    after tokens were already sent to the caller yields a StreamedError
    instead, since silently restarting would duplicate what the caller
    already has.
    """
    prompt = _build_ndjson_prompt(content, query)
    provider = settings.LLM_PROVIDER.lower()

    if provider == "ollama":
        async for item in _stream_from_ollama(prompt, query):
            yield item
        return

    if provider not in ("brev", "openai-compatible"):
        yield StreamedError(
            message=f"Streaming suggestions requires LLM_PROVIDER in ollama|brev|openai-compatible (currently '{provider}')"
        )
        return

    try:
        async for item in _stream_from_openai_compatible(prompt, query, provider):
            yield item
    except _StreamNotStarted as e:
        logger.warning(f"[ClauseSuggestionsAgent] {provider} stream failed before any token: {e.__cause__}")
        if settings.LLM_FALLBACK_PROVIDER.lower() != "ollama":
            yield StreamedError(message=classify_llm_error(e.__cause__).message)
            return
        async for item in _stream_from_ollama(prompt, query):
            yield item


def _parse_stream_line(line: str) -> tuple[Optional[StreamItem], int]:
    """Returns (parsed item or None, 1 if the line was dropped as malformed else 0)."""
    try:
        data = json.loads(line)
    except json.JSONDecodeError as e:
        logger.warning(f"[ClauseSuggestionsAgent] dropping unparseable stream line: {e}")
        return None, 1

    try:
        if data.get("type") == "paragraph":
            return StreamedParagraph(**data), 0
        if data.get("type") == "suggestion":
            return StreamedSuggestion(**data), 0
    except ValidationError as e:
        logger.warning(f"[ClauseSuggestionsAgent] dropping malformed suggestion line: {e}")
        return None, 1

    return None, 0

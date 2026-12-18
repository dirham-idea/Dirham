"""AI Chat agent (FR-AI-10): a tool-calling loop run inside the backend.

Replaces the Hermes Agent bridge (#62). Hermes's `identity_header` turned out
to be a value fixed at connect time, not copied per request, so one shared
Hermes could only ever act as nobody (every tool refused) or as one fixed
user (a cross-tenant leak). Running the loop here means every tool call
executes with the logged-in caller's own identity, through the same
access checks as the REST API (`app/services/mcp_tools.py`).

The loop streams straight from the active provider's OpenAI-compatible
endpoint (Brev vLLM, openai-compatible, or Ollama's /v1), like the
suggestions stream does, so tokens reach the browser as they are generated.
Failures raise; the caller maps them to a typed `error` event (NFR-01).
"""
import json
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Awaitable, Callable, Dict, List, Optional

import openai
from fastapi import HTTPException

from app.config import settings
from app.exceptions import HTTPBaseException, LLMInvalidOutput, LLMUnavailable
from app.logger import logger
from app.services import mcp_tools
from app.services.llm import reasoning_sampling
from app.services.mcp_identity import McpIdentity

# A question needing more than this many tool rounds is looping, not
# researching: stop and say so rather than burn the GPU.
MAX_TOOL_ROUNDS = 6

SYSTEM_PROMPT = """You are Derham's contract assistant. Answer only using facts you \
obtained by calling your tools this turn (list_my_contracts, get_contract, \
search_clauses, search_policies). Never invent a contract name, clause id, clause \
text, policy name or number. If your tools don't cover the question, say so plainly \
instead of guessing. Findings are decision support, not legal advice.

Answer in the language the user wrote in. If a contract_id is given below, look \
inside that contract first.

When it helps the reader, ALSO include exactly one fenced block, written as:
```derham
{"type": "search_results", "results": [{"title": "...", "url": "...", "snippet": "..."}]}
```
or
```derham
{"type": "diagram", "diagram_type": "timeline", "title": "...", "items": [{"label": "...", "date": "..."}]}
```
Only emit a ```derham block when you actually have that data from a tool call this \
turn — never fabricate entries. Omit it entirely for a plain prose answer."""

TOOLS: List[dict] = [
    {
        "type": "function",
        "function": {
            "name": "list_my_contracts",
            "description": "List the contracts the user can see (id, file name, status, category).",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_contract",
            "description": "One contract's status, category, compliance score, risk findings and clause count.",
            "parameters": {
                "type": "object",
                "properties": {"contract_id": {"type": "string"}},
                "required": ["contract_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_clauses",
            "description": "Clauses of one contract whose heading or text contains the query (plain substring).",
            "parameters": {
                "type": "object",
                "properties": {"contract_id": {"type": "string"}, "query": {"type": "string"}},
                "required": ["contract_id", "query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_policies",
            "description": "Policies in the user's own library, optionally filtered by text, country or policy type.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "country": {"type": "string"},
                    "policy_type": {"type": "string"},
                },
            },
        },
    },
]

ToolFn = Callable[..., Awaitable[Any]]
TOOL_FUNCTIONS: Dict[str, ToolFn] = {
    "list_my_contracts": mcp_tools.list_my_contracts,
    "get_contract": mcp_tools.get_contract,
    "search_clauses": mcp_tools.search_clauses,
    "search_policies": mcp_tools.search_policies,
}


@dataclass
class ChatEvent:
    """One SSE event for /chat/stream: token, tool_call, or done."""

    event: str
    data: dict = field(default_factory=dict)


def client_config() -> tuple[str, str, str, int, dict]:
    """(base_url, api_key, model_id, timeout, sampling) of the active provider's
    OpenAI-compatible endpoint."""
    provider = settings.LLM_PROVIDER.lower()
    if provider == "brev":
        if not settings.BREV_LLM_BASE_URL or not settings.BREV_LLM_API_KEY:
            raise LLMUnavailable("LLM_PROVIDER=brev but BREV_LLM_BASE_URL/BREV_LLM_API_KEY are not configured")
        return (
            settings.BREV_LLM_BASE_URL,
            settings.BREV_LLM_API_KEY,
            settings.BREV_LLM_MODEL,
            settings.BREV_LLM_TIMEOUT,
            reasoning_sampling(settings.LLM_REASONING_CHAT),
        )
    if provider == "openai-compatible":
        if not settings.GROQ_API_KEY:
            raise LLMUnavailable("LLM_PROVIDER=openai-compatible but GROQ_API_KEY is not configured")
        return (settings.GROQ_BASE_URL, settings.GROQ_API_KEY, settings.GROQ_MODEL,
                settings.LLM_TIMEOUT, {"temperature": settings.LLM_TEMPERATURE})
    if provider == "ollama":
        return (f"{settings.OLLAMA_BASE_URL.rstrip('/')}/v1", "ollama", settings.OLLAMA_MODEL,
                settings.LLM_TIMEOUT, {"temperature": settings.LLM_TEMPERATURE})
    raise LLMUnavailable(f"AI Chat needs an OpenAI-compatible provider (brev, openai-compatible, ollama), not {provider!r}")


async def run_tool(identity: McpIdentity, name: str, raw_arguments: str) -> dict:
    """Runs one tool as the caller. Access errors and bad arguments go back to
    the model as `{"error": ...}` so it can tell the user, never as data."""
    fn = TOOL_FUNCTIONS.get(name)
    if fn is None:
        return {"error": f"Unknown tool {name!r}"}
    try:
        arguments = json.loads(raw_arguments or "{}")
        if not isinstance(arguments, dict):
            raise ValueError("arguments must be a JSON object")
    except ValueError as e:
        return {"error": f"Invalid arguments for {name}: {e}"}
    try:
        return {"result": await fn(identity, **arguments)}
    except HTTPBaseException as e:
        return {"error": e.message}
    except HTTPException as e:
        # check_contract_access refuses with FastAPI's own 403.
        return {"error": str(e.detail)}
    except TypeError as e:
        return {"error": f"Invalid arguments for {name}: {e}"}


def _merge_tool_call_delta(calls: Dict[int, dict], delta_call: Any) -> None:
    """Streamed tool calls arrive in fragments keyed by index: the id and name
    once, the JSON arguments in pieces."""
    index = getattr(delta_call, "index", None) or 0
    call = calls.setdefault(index, {"id": None, "name": "", "arguments": ""})
    if getattr(delta_call, "id", None):
        call["id"] = delta_call.id
    fn = getattr(delta_call, "function", None)
    if fn is not None:
        if getattr(fn, "name", None):
            call["name"] += fn.name
        if getattr(fn, "arguments", None):
            call["arguments"] += fn.arguments


async def run_chat(
    identity: McpIdentity, message: str, contract_id: Optional[str] = None
) -> AsyncIterator[ChatEvent]:
    base_url, api_key, model_id, timeout, sampling = client_config()
    client = openai.AsyncOpenAI(base_url=base_url, api_key=api_key, timeout=timeout)

    user_content = f"[contract_id: {contract_id}]\n{message}" if contract_id else message
    messages: List[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]

    for round_no in range(MAX_TOOL_ROUNDS):
        try:
            stream = await client.chat.completions.create(
                model=model_id, messages=messages, tools=TOOLS, stream=True, **sampling
            )
        except openai.APIConnectionError as e:
            # Not a ConnectionError subclass, so classify_llm_error would
            # report it as bad output instead of an unreachable model.
            raise LLMUnavailable(f"The LLM provider is unreachable: {e}") from e
        content = ""
        calls: Dict[int, dict] = {}
        async for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            for delta_call in getattr(delta, "tool_calls", None) or []:
                _merge_tool_call_delta(calls, delta_call)
            if delta.content:
                content += delta.content
                yield ChatEvent("token", {"text": delta.content})

        if not calls:
            yield ChatEvent("done")
            return

        ordered = [calls[i] for i in sorted(calls)]
        messages.append({
            "role": "assistant",
            "content": content or None,
            "tool_calls": [
                {"id": c["id"] or f"call_{round_no}_{i}", "type": "function",
                 "function": {"name": c["name"], "arguments": c["arguments"] or "{}"}}
                for i, c in enumerate(ordered)
            ],
        })
        for i, call in enumerate(ordered):
            yield ChatEvent("tool_call", {"name": call["name"], "arguments": call["arguments"]})
            result = await run_tool(identity, call["name"], call["arguments"])
            logger.info(f"[chat] tool={call['name']} ok={'error' not in result}")
            messages.append({
                "role": "tool",
                "tool_call_id": call["id"] or f"call_{round_no}_{i}",
                "content": json.dumps(result, default=str),
            })

    raise LLMInvalidOutput(f"AI Chat gave up after {MAX_TOOL_ROUNDS} tool rounds without an answer")

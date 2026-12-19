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
from app.services import law_tools, mcp_tools
from app.services.law_domains import registry
from app.services.llm import hosted_sampling, reasoning_sampling
from app.services.mcp_identity import McpIdentity

# A question needing more than this many tool rounds is looping, not
# researching: stop and say so rather than burn the GPU.
MAX_TOOL_ROUNDS = 6

LAW_RULES = """For a legal question, call search_law first (rephrase and search again \
if the first results miss), and use search_journal only when the library has nothing. \
If neither covers the question, say "The law library does not cover this" and stop.

Cite every article you rely on with its id in double brackets, quoting its own words \
copied exactly from the tool result: [[DZ-LOI-18-07-art-7: « Le traitement des \
données à caractère personnel ne peut être effectué qu'avec le consentement exprès \
de la personne concernée »]]. Name the article and law in your sentence too, e.g. \
"Article 7 of Loi 18-07 says …". A Journal Officiel text is cited [[JO-118827]]. \
Cite nothing a tool did not return. If an article's amended_since is not empty, say \
its wording may predate those amendments. If in_force is false, say it is repealed.

Answer in the language the user wrote in (Arabic, French or English); quote the \
article in the language you answer in when the tool gave that text. End with one \
short line saying this is decision support, not legal advice, and that a lawyer \
should confirm it for their case."""

RICH_BLOCKS = """When it helps the reader, ALSO include exactly one fenced block, written as:
```derham
{"type": "search_results", "results": [{"title": "...", "url": "...", "snippet": "..."}]}
```
or
```derham
{"type": "diagram", "diagram_type": "timeline", "title": "...", "items": [{"label": "...", "date": "..."}]}
```
Only emit a ```derham block when you actually have that data from a tool call this \
turn — never fabricate entries. Omit it entirely for a plain prose answer."""

# One assistant for the user's contracts and the law:
# a question about a clause usually turns into a question about the law, and
# the other way round, so splitting them only made people pick a chat.
SYSTEM_PROMPT = f"""You are Derham's assistant, for the user's contracts and for \
Algerian law. Answer only from what your tools returned this turn: list_my_contracts, \
get_contract, search_clauses and search_policies for the user's own contracts and \
policies; search_law and get_law_article for the reviewed Algerian law library; \
search_journal for the wider Journal Officiel. Never answer from memory, and never \
invent a contract name, clause, policy, law, article number or quote. If a \
contract_id is given below, look inside that contract first. Ask one short \
clarifying question instead of guessing when a question is too vague to search.

{LAW_RULES}

When the user would need a lawyer (a dispute, a deadline, a decision with real \
consequences), say so. Never name a lawyer.

{RICH_BLOCKS}"""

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

LAW_TOOL_SCHEMAS: List[dict] = [
    {
        "type": "function",
        "function": {
            "name": "search_law",
            "description": "Search the reviewed Algerian law library (articles in force, French and Arabic text copied from the Journal Officiel). Use for any legal question.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "The legal question or its key terms, in French or Arabic works best."},
                    "domain": {"type": "string", "enum": registry().slugs, "description": "Optional area of law."},
                    "include_repealed": {"type": "boolean", "description": "Also return repealed articles (for history questions)."},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_law_article",
            "description": "One law-library article by id (e.g. DZ-LOI-18-07-art-7), with both languages.",
            "parameters": {
                "type": "object",
                "properties": {"article_id": {"type": "string"}},
                "required": ["article_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_journal",
            "description": "Search the whole Journal Officiel corpus (laws, ordinances, decrees, orders; repealed texts excluded). Wider than the library but not reviewed: use when search_law finds nothing.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "year_from": {"type": "integer"},
                    "year_to": {"type": "integer"},
                },
                "required": ["query"],
            },
        },
    },
]
# The caller's contracts and policies, and the law.
TOOLS = TOOLS + LAW_TOOL_SCHEMAS
# Earlier turns sent back with a question, so a follow-up ("and for a CDD?")
# has its context. Text only, capped: the tools are re-run for every turn.
MAX_HISTORY_MESSAGES = 10
MAX_HISTORY_CHARS = 4000

ToolFn = Callable[..., Awaitable[Any]]
TOOL_FUNCTIONS: Dict[str, ToolFn] = {
    "list_my_contracts": mcp_tools.list_my_contracts,
    "get_contract": mcp_tools.get_contract,
    "search_clauses": mcp_tools.search_clauses,
    "search_policies": mcp_tools.search_policies,
    **law_tools.LAW_TOOLS,
}


@dataclass
class ChatEvent:
    """One SSE event for /chat/stream: token, tool_call, citations, or done."""

    event: str
    data: dict = field(default_factory=dict)


def client_configs() -> List[tuple[str, str, str, int, dict]]:
    """The primary provider's config, then Ollama's when it is the fallback
    (FR-AI-11). The agents get this from agno's FallbackConfig; the chat
    streams through the raw client, so it walks the list itself."""
    configs = [client_config()]
    provider = settings.LLM_PROVIDER.lower()
    if settings.LLM_FALLBACK_PROVIDER.lower() == "ollama" and provider != "ollama":
        configs.append(_ollama_config())
    return configs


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
                settings.LLM_TIMEOUT, hosted_sampling(settings.LLM_REASONING_CHAT))
    return _ollama_config(provider)


def _ollama_config(provider: str = "ollama") -> tuple[str, str, str, int, dict]:
    if provider == "ollama":
        return (f"{settings.OLLAMA_BASE_URL.rstrip('/')}/v1", "ollama", settings.OLLAMA_MODEL,
                settings.LLM_TIMEOUT, {"temperature": settings.LLM_TEMPERATURE})
    raise LLMUnavailable(f"AI Chat needs an OpenAI-compatible provider (brev, openai-compatible, ollama), not {provider!r}")


async def run_tool(
    identity: McpIdentity, name: str, raw_arguments: str, allowed: Optional[set] = None
) -> dict:
    """Runs one tool as the caller. Access errors and bad arguments go back to
    the model as `{"error": ...}` so it can tell the user, never as data.
    `allowed` is the chat's own tool set: a tool outside it is refused even
    if the model names it."""
    fn = TOOL_FUNCTIONS.get(name)
    if fn is None or (allowed is not None and name not in allowed):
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


def history_messages(history: Optional[List[dict]]) -> List[dict]:
    """The last turns the client sent, as plain user/assistant text."""
    out = []
    for m in (history or [])[-MAX_HISTORY_MESSAGES:]:
        role, content = m.get("role"), m.get("content")
        if role in ("user", "assistant") and isinstance(content, str) and content.strip():
            out.append({"role": role, "content": content[:MAX_HISTORY_CHARS]})
    return out


async def _open_stream(configs: List[tuple], messages: List[dict], tools: List[dict]):
    """Opens the completion stream on the first provider that answers. A
    provider that cannot be reached is dropped from `configs` for the rest
    of this chat turn, so later tool rounds go straight to the one that
    worked. Only an unreachable provider falls through: a provider that
    answered with an error is a real failure and is raised."""
    while True:
        base_url, api_key, model_id, timeout, sampling = configs[0]
        client = openai.AsyncOpenAI(base_url=base_url, api_key=api_key, timeout=timeout)
        try:
            return await client.chat.completions.create(
                model=model_id, messages=messages, tools=tools, stream=True, **sampling
            )
        except openai.APIConnectionError as e:
            if len(configs) > 1:
                logger.warning(f"[chat] {model_id} unreachable ({e}); falling back to {configs[1][2]}")
                configs.pop(0)
                continue
            # Not a ConnectionError subclass, so classify_llm_error would
            # report it as bad output instead of an unreachable model.
            raise LLMUnavailable(f"The LLM provider is unreachable: {e}") from e


async def run_chat(
    identity: McpIdentity,
    message: str,
    contract_id: Optional[str] = None,
    history: Optional[List[dict]] = None,
) -> AsyncIterator[ChatEvent]:
    system_prompt, tools = SYSTEM_PROMPT, TOOLS
    allowed = {t["function"]["name"] for t in tools}
    configs = client_configs()

    user_content = f"[contract_id: {contract_id}]\n{message}" if contract_id else message
    messages: List[dict] = [
        {"role": "system", "content": system_prompt},
        *history_messages(history),
        {"role": "user", "content": user_content},
    ]
    # Everything the user saw: text written beside a tool call counts too.
    answer = ""

    session = law_tools.CitationSession()
    for round_no in range(MAX_TOOL_ROUNDS):
        stream = await _open_stream(configs, messages, tools)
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
                answer += delta.content
                yield ChatEvent("token", {"text": delta.content})

        if not calls:
            # FR-LAW-11: every citation is checked against what the law tools
            # returned before the answer is final; the UI shows unverified
            # ones as removed.
            citations = law_tools.verify_answer(answer, session)
            if citations:
                yield ChatEvent("citations", {"citations": [c.as_dict() for c in citations]})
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
            result = await run_tool(identity, call["name"], call["arguments"], allowed)
            logger.info(f"[chat] tool={call['name']} ok={'error' not in result}")
            if "result" in result and call["name"] in law_tools.LAW_TOOLS:
                session.record(call["name"], result["result"])
                result = {"result": law_tools.for_model(call["name"], result["result"])}
            messages.append({
                "role": "tool",
                "tool_call_id": call["id"] or f"call_{round_no}_{i}",
                "content": json.dumps(result, default=str),
            })

    raise LLMInvalidOutput(f"AI Chat gave up after {MAX_TOOL_ROUNDS} tool rounds without an answer")

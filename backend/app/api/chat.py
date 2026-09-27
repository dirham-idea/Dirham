"""Real AI Legal Assistant bridge to Hermes Agent (FR-AI-10, #62).

Authenticates the caller, mints a short-lived MCP identity token, forwards
the turn to Hermes's OpenAI-compatible API server with that token as a
header, and re-streams Hermes's output as our own SSE event contract
(token/tool_call/rich_block/error/done). Never a silent or fabricated
answer (NFR-01) — every failure maps through classify_llm_error to a typed
`error` event.
"""
import json
import time
from typing import AsyncIterator, Optional

import openai
from fastapi import APIRouter, Body, Depends
from fastapi.responses import StreamingResponse

from app.config import settings
from app.deps.deps import get_current_user
from app.exceptions import LLMUnavailable
from app.logger import logger
from app.models.user import User
from app.services.llm import classify_llm_error
from app.services.mcp_identity import mint_identity_token

router = APIRouter(prefix="/chat", tags=["AI Chat"])

# Instructs Hermes to ground every claim in its tool calls (list_my_contracts,
# get_contract, search_clauses, search_policies — served by our MCP bridge,
# scoped to the identity token on this request) and to emit one optional
# fenced ```derham block per message for the frontend's rich rendering
# (FR-AI-10's preview cards / diagrams) — never invented, only from tool
# results the model actually received this turn.
CHAT_SYSTEM_PROMPT = """You are Derham's contract assistant. Answer only using facts you \
obtained by calling your tools (list_my_contracts, get_contract, search_clauses, \
search_policies) this turn — never invent a contract name, clause id, clause text, \
policy name or number. If your tools don't cover the question, say so plainly instead \
of guessing.

If a contract_id is given below, prefer looking inside that contract first.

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


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.post("/stream")
async def chat_stream(
    message: str = Body(..., embed=True),
    contract_id: Optional[str] = Body(None, embed=True),
    user: User = Depends(get_current_user),
):
    identity_token = mint_identity_token(str(user.id), user.email, contract_id)

    async def event_stream() -> AsyncIterator[str]:
        if not settings.HERMES_BASE_URL:
            err = LLMUnavailable("AI chat isn't configured (HERMES_BASE_URL unset)")
            yield _sse("error", {"message": err.message, "code": err.code})
            return

        user_content = message
        if contract_id:
            user_content = f"[contract_id: {contract_id}]\n{message}"

        client = openai.AsyncOpenAI(
            base_url=settings.HERMES_BASE_URL,
            api_key=settings.HERMES_API_KEY or "not-required",
            timeout=settings.HERMES_TIMEOUT,
            default_headers={settings.MCP_IDENTITY_HEADER: identity_token},
        )

        started = time.monotonic()
        try:
            stream = await client.chat.completions.create(
                model=settings.HERMES_MODEL,
                messages=[
                    {"role": "system", "content": CHAT_SYSTEM_PROMPT},
                    {"role": "user", "content": user_content},
                ],
                stream=True,
            )
            async for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                for tool_call in getattr(delta, "tool_calls", None) or []:
                    fn = getattr(tool_call, "function", None)
                    yield _sse("tool_call", {
                        "name": getattr(fn, "name", None),
                        "arguments": getattr(fn, "arguments", None),
                    })
                if delta.content:
                    yield _sse("token", {"text": delta.content})

            logger.info(f"[chat] model={settings.HERMES_MODEL} completed in {time.monotonic() - started:.1f}s")
            yield _sse("done", {})
        except Exception as e:
            logger.error(f"[chat] model={settings.HERMES_MODEL} failed after {time.monotonic() - started:.1f}s: {e}")
            err = classify_llm_error(e)
            yield _sse("error", {"message": err.message, "code": err.code})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

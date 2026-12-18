"""AI Legal Assistant (FR-AI-10): POST /chat/stream.

Runs the chat agent (`services/chat_agent.py`) as the logged-in caller and
streams its output as our SSE event contract (token/tool_call/error/done).
Never a silent or fabricated answer (NFR-01): every failure maps through
classify_llm_error to a typed `error` event.
"""
import json
import time
from typing import AsyncIterator, List, Literal, Optional

from fastapi import APIRouter, Body, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.deps.deps import get_current_user
from app.logger import logger
from app.models.user import User
from app.services import chat_agent
from app.services.llm import classify_llm_error
from app.services.mcp_identity import McpIdentity

router = APIRouter(prefix="/chat", tags=["AI Chat"])


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=20000)


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.post("/stream")
async def chat_stream(
    message: str = Body(..., embed=True),
    contract_id: Optional[str] = Body(None, embed=True),
    # "contracts" (the AI Chat) or "law" (the law assistant, FR-LAW-17).
    mode: Literal["contracts", "law"] = Body("contracts", embed=True),
    history: Optional[List[ChatTurn]] = Body(None, embed=True),
    user: User = Depends(get_current_user),
):
    # Built from the authenticated session, never from the request body:
    # every tool call re-checks this user's real access.
    identity = McpIdentity(user_id=str(user.id), email=user.email, contract_id=contract_id)

    async def event_stream() -> AsyncIterator[str]:
        started = time.monotonic()
        try:
            async for ev in chat_agent.run_chat(
                identity, message, contract_id, mode=mode,
                history=[t.model_dump() for t in history or []],
            ):
                yield _sse(ev.event, ev.data)
            logger.info(f"[chat] completed in {time.monotonic() - started:.1f}s")
        except Exception as e:
            logger.error(f"[chat] failed after {time.monotonic() - started:.1f}s: {e}")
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

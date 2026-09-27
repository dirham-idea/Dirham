import asyncio
import json

from beanie import PydanticObjectId
from beanie.operators import In
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.deps.deps import get_current_user
from app.deps.roles import require_contract_role
from app.models.documentUploaded import ContractDocument
from app.models.organization import Role
from app.models.user import User
from app.services.presence import get_active_viewers, heartbeat

router = APIRouter(prefix="/contract", tags=["Presence"])

# Same interval jobs.py's stream uses — frequent enough that the "someone
# else is editing" banner appears/disappears without a noticeable lag,
# cheap enough for a single-document lookup to run this often.
POLL_INTERVAL_SECONDS = 2


@router.post("/{contract_id}/presence/heartbeat")
async def send_heartbeat(
    contract_id: PydanticObjectId,
    user: User = Depends(get_current_user),
    _contract: ContractDocument = Depends(require_contract_role(Role.VIEWER)),
):
    await heartbeat(str(contract_id), str(user.id))
    return {"status": "ok"}


@router.get("/{contract_id}/presence/stream")
async def stream_presence(
    contract_id: PydanticObjectId,
    request: Request,
    user: User = Depends(get_current_user),
    _contract: ContractDocument = Depends(require_contract_role(Role.VIEWER)),
):
    async def event_stream():
        while True:
            if await request.is_disconnected():
                return

            viewer_ids = await get_active_viewers(str(contract_id), str(user.id))
            viewers = []
            if viewer_ids:
                other_users = await User.find(
                    In(User.id, [PydanticObjectId(uid) for uid in viewer_ids])
                ).to_list()
                viewers = [
                    {"user_id": str(u.id), "full_name": u.full_name} for u in other_users
                ]

            yield f"data: {json.dumps({'viewers': viewers})}\n\n"
            await asyncio.sleep(POLL_INTERVAL_SECONDS)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

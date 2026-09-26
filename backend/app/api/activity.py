from beanie import PydanticObjectId
from fastapi import APIRouter, Depends, HTTPException, Query

from app.deps.deps import get_current_user
from app.deps.roles import require_contract_role
from app.models.documentUploaded import ContractDocument
from app.models.organization import Role
from app.models.user import User
from app.services.activity import get_activity_feed, get_contract_activity_feed, verify_org_chain
from app.services.organizations import get_or_create_personal_org, get_user_role_in_org

router = APIRouter(prefix="/activity", tags=["Activity"])
contract_activity_router = APIRouter(tags=["Activity"])


def _entry_response(entry) -> dict:
    return {
        "id": str(entry.id),
        "actor_id": entry.actor_id,
        "action_type": entry.action_type,
        "target_type": entry.target_type,
        "target_id": entry.target_id,
        "metadata": entry.metadata,
        "created_at": entry.created_at.isoformat(),
    }


@router.get("/")
async def list_activity(
    skip: int = Query(0),
    limit: int = Query(50),
    user: User = Depends(get_current_user),
):
    org = await get_or_create_personal_org(str(user.id), user.full_name)
    entries = await get_activity_feed(str(org.id), skip=skip, limit=limit)
    return [_entry_response(e) for e in entries]


@router.get("/verify")
async def verify_activity(user: User = Depends(get_current_user)):
    """Admin-only: walks the caller's org's hash chain and reports whether
    it's intact, or the id of the first entry whose hash doesn't match —
    a sign that row was edited or deleted directly in the DB."""
    org = await get_or_create_personal_org(str(user.id), user.full_name)
    role = await get_user_role_in_org(str(user.id), str(org.id))
    if role != Role.ADMIN:
        raise HTTPException(status_code=403, detail="Requires admin role")

    return await verify_org_chain(str(org.id))


@contract_activity_router.get("/contract/{contract_id}/activity")
async def list_contract_activity(
    contract_id: PydanticObjectId,
    skip: int = Query(0),
    limit: int = Query(50),
    _contract: ContractDocument = Depends(require_contract_role(Role.VIEWER)),
):
    entries = await get_contract_activity_feed(str(contract_id), skip=skip, limit=limit)
    return [_entry_response(e) for e in entries]

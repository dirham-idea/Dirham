import csv
import io
from datetime import datetime, timedelta, timezone
from typing import Optional

from beanie import PydanticObjectId
from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.deps.deps import get_current_user
from app.deps.roles import require_contract_role
from app.models.documentUploaded import ContractDocument
from app.models.organization import Role
from app.models.user import User
from app.services.activity import get_activity_feed, get_contract_activity_feed, purge_org_activity, verify_org_chain
from app.services.organizations import get_or_create_personal_org, get_user_role_in_org
from app.services.settings import get_org_settings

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


async def _require_admin(user: User) -> str:
    """Same inline org-admin gate as /activity/verify and settings.py's
    org PATCH — no shared dependency exists for org-level (as opposed to
    per-contract) role checks yet."""
    org = await get_or_create_personal_org(str(user.id), user.full_name)
    role = await get_user_role_in_org(str(user.id), str(org.id))
    if role != Role.ADMIN:
        raise HTTPException(status_code=403, detail="Requires admin role")
    return str(org.id)


@router.get("/")
async def list_activity(
    skip: int = Query(0),
    limit: int = Query(50),
    actor_id: Optional[str] = Query(None),
    action_type: Optional[str] = Query(None),
    target_type: Optional[str] = Query(None),
    target_id: Optional[str] = Query(None),
    from_date: Optional[datetime] = Query(None, alias="from"),
    to_date: Optional[datetime] = Query(None, alias="to"),
    user: User = Depends(get_current_user),
):
    org = await get_or_create_personal_org(str(user.id), user.full_name)
    entries, total = await get_activity_feed(
        str(org.id),
        skip=skip,
        limit=limit,
        actor_id=actor_id,
        action_type=action_type,
        target_type=target_type,
        target_id=target_id,
        from_date=from_date,
        to_date=to_date,
    )
    return {"items": [_entry_response(e) for e in entries], "total": total}


@router.get("/verify")
async def verify_activity(user: User = Depends(get_current_user)):
    """Admin-only: walks the caller's org's hash chain and reports whether
    it's intact, or the id of the first entry whose hash doesn't match —
    a sign that row was edited or deleted directly in the DB."""
    org_id = await _require_admin(user)
    return await verify_org_chain(org_id)


@router.get("/export.csv")
async def export_activity_csv(
    actor_id: Optional[str] = Query(None),
    action_type: Optional[str] = Query(None),
    target_type: Optional[str] = Query(None),
    target_id: Optional[str] = Query(None),
    from_date: Optional[datetime] = Query(None, alias="from"),
    to_date: Optional[datetime] = Query(None, alias="to"),
    user: User = Depends(get_current_user),
):
    """FR-AUD-03: admin-only, same filters as the feed, everything matching
    (no pagination — an export is meant to be complete)."""
    org_id = await _require_admin(user)
    entries, _ = await get_activity_feed(
        org_id,
        skip=0,
        limit=1_000_000,
        actor_id=actor_id,
        action_type=action_type,
        target_type=target_type,
        target_id=target_id,
        from_date=from_date,
        to_date=to_date,
    )

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["id", "created_at", "actor_id", "action_type", "target_type", "target_id", "metadata"])
    for entry in entries:
        writer.writerow(
            [
                str(entry.id),
                entry.created_at.isoformat(),
                entry.actor_id,
                entry.action_type,
                entry.target_type,
                entry.target_id,
                entry.metadata,
            ]
        )
    buffer.seek(0)
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=audit-trail.csv"},
    )


@router.post("/purge")
async def purge_activity(
    before: Optional[datetime] = Body(None, embed=True),
    user: User = Depends(get_current_user),
):
    """Admin-only. Deletes entries older than `before` (default: the org's
    configured retention_days, from #21's OrgSettings) — the purge itself
    is written to the chain before anything is deleted."""
    org_id = await _require_admin(user)
    if before is None:
        org_settings = await get_org_settings(org_id)
        before = datetime.now(timezone.utc) - timedelta(days=org_settings.retention_days)
    purged_count = await purge_org_activity(org_id, str(user.id), before)
    return {"purged_count": purged_count, "before": before.isoformat()}


@contract_activity_router.get("/contract/{contract_id}/activity")
async def list_contract_activity(
    contract_id: PydanticObjectId,
    skip: int = Query(0),
    limit: int = Query(50),
    _contract: ContractDocument = Depends(require_contract_role(Role.VIEWER)),
):
    entries = await get_contract_activity_feed(str(contract_id), skip=skip, limit=limit)
    return [_entry_response(e) for e in entries]

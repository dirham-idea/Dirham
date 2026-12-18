"""Contract jurisdictions (FR-COMP-09): an editor corrects what extraction
read. A field set here is never overwritten by a later extraction."""
from datetime import datetime, timezone
from typing import Any, List, Literal, Optional

from beanie import PydanticObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.deps.deps import get_current_user
from app.deps.roles import require_contract_role
from app.models.documentUploaded import ContractDocument
from app.models.organization import Role
from app.models.user import User
from app.services.activity import log_activity
from app.services.jurisdictions import FIELDS, to_code

router = APIRouter(prefix="/contract", tags=["Jurisdictions"])


class PartyIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    country: Optional[str] = None


class ForumIn(BaseModel):
    type: Literal["court", "arbitration"]
    seat: Optional[str] = Field(default=None, max_length=200)
    country: Optional[str] = None


class JurisdictionUpdate(BaseModel):
    field: Literal["governing_law", "parties", "place_of_performance", "forum"]
    # A country code or name for governing_law / place_of_performance, a
    # list of parties, or a forum. None records "not in the contract".
    value: Optional[Any] = None


def _code(raw: Optional[str], what: str) -> Optional[str]:
    if raw in (None, ""):
        return None
    code = to_code(raw)
    if code is None:
        raise HTTPException(status_code=400, detail=f"{what}: unknown country {raw!r}; use an ISO 3166-1 alpha-2 code")
    return code


def _value(field: str, raw: Any) -> Any:
    if raw is None:
        return None
    if field in ("governing_law", "place_of_performance"):
        if not isinstance(raw, str):
            raise HTTPException(status_code=400, detail=f"{field} must be a country code")
        return _code(raw, field)
    if field == "parties":
        if not isinstance(raw, list):
            raise HTTPException(status_code=400, detail="parties must be a list")
        parties: List[PartyIn] = [PartyIn.model_validate(p) for p in raw]
        return [{"name": p.name, "country": _code(p.country, "parties")} for p in parties]
    forum = ForumIn.model_validate(raw)
    return {"type": forum.type, "seat": forum.seat, "country": _code(forum.country, "forum")}


@router.patch("/{contract_id}/jurisdictions")
async def update_jurisdiction(
    contract_id: PydanticObjectId,
    body: JurisdictionUpdate,
    user: User = Depends(get_current_user),
    contract: ContractDocument = Depends(require_contract_role(Role.EDITOR)),
):
    value = _value(body.field, body.value)
    record = dict(contract.jurisdictions or {"status": "done", "values": {}, "user_set": []})
    values = dict(record.get("values") or {})
    values[body.field] = {
        "value": value,
        "status": "found" if value not in (None, []) else "absent",
        "clause_id": None,
        "source_quote": None,
        "note": f"Set by {user.full_name or user.email}",
    }
    record["values"] = values
    record["user_set"] = sorted(set(record.get("user_set") or []) | {body.field})
    record.setdefault("status", "done")
    await contract.update({"$set": {"jurisdictions": record, "last_updated": datetime.now(timezone.utc)}})
    if contract.org_id:
        await log_activity(
            org_id=contract.org_id, actor_id=str(user.id), action_type="contract.jurisdiction_updated",
            target_type="contract", target_id=str(contract_id), metadata={"field": body.field},
        )
    return record


assert set(FIELDS) == {"governing_law", "parties", "place_of_performance", "forum"}

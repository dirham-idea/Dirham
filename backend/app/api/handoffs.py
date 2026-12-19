"""Lawyer hand-off: send a contract and its findings to a partner lawyer.

Dirham is a document and compliance tool (Law 13-07): it points at the law,
the legal opinion is a lawyer's. This is the "faire valider par un avocat
partenaire" button. A hand-off snapshots the findings the client chose to
send, lands in the partner's queue, and carries the lawyer's opinion back
onto the contract. It never changes the contract's business status.
"""
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional

import yaml
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app import exceptions
from app.deps.deps import get_current_user
from app.deps.roles import check_contract_access, require_contract_role
from app.models.documentUploaded import ContractDocument
from app.models.lawyer_handoff import (
    OPEN_STATUSES,
    HandoffEvent,
    HandoffFinding,
    HandoffStatus,
    LawyerHandoff,
)
from app.models.organization import Membership, Role
from app.models.user import User
from app.services.activity import log_activity
from app.services.law_domains import registry

router = APIRouter(tags=["Lawyer hand-off"])

PARTNERS_PATH = Path(__file__).resolve().parent.parent / "demo_data" / "partner_lawyers.yaml"
SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


@lru_cache(maxsize=1)
def partners() -> dict[str, dict]:
    data = yaml.safe_load(PARTNERS_PATH.read_text(encoding="utf-8"))
    return {p["id"]: p for p in data["partners"]}


def ranked_partners(category: Optional[str]) -> list[dict]:
    """Every partner, those whose practice covers the contract's domains first
    (the specific domain before the civil base, which everyone shares)."""
    wanted = [d for d in registry().domains_for_category(category) if d != "civil"]

    def rank(p: dict) -> tuple:
        hits = [d for d in wanted if d in p["domains"]]
        return (-len(hits), p["response_hours"], p["name"])

    out = []
    for p in sorted(partners().values(), key=rank):
        out.append(p | {"match": any(d in p["domains"] for d in wanted)})
    return out


def _view(h: LawyerHandoff) -> dict:
    return {
        "id": str(h.id), "reference": h.reference, "contract_id": h.contract_id, "contract_name": h.contract_name,
        "partner": h.partner, "requested_by_name": h.requested_by_name, "note": h.note, "urgent": h.urgent,
        "findings": [f.model_dump() for f in h.findings], "score_at_handoff": h.score_at_handoff,
        "status": h.status.value, "events": [e.model_dump() for e in h.events], "opinion": h.opinion,
        "due_at": h.due_at, "created_at": h.created_at, "updated_at": h.updated_at,
    }


def _snapshot(contract: ContractDocument, finding_ids: list[str]) -> list[HandoffFinding]:
    by_id = {str(f.get("finding_id")): f for f in (contract.risks or [])}
    missing = [i for i in finding_ids if i not in by_id]
    if missing:
        raise exceptions.ValidationError(f"Unknown finding(s) on this contract: {', '.join(missing)}.")
    out = []
    for fid in finding_ids:
        f = by_id[fid]
        out.append(HandoffFinding(
            finding_id=fid, title=f.get("title") or "Constat", severity=str(f.get("severity") or "medium"),
            articles=[r["article_id"] for r in (f.get("law_references") or []) if r.get("article_id")],
        ))
    return sorted(out, key=lambda f: SEVERITY_ORDER.get(f.severity, 9))


async def _reference() -> str:
    # Human-readable and per year, like a cabinet's file number.
    year = datetime.now(timezone.utc).year
    n = await LawyerHandoff.find({"reference": {"$regex": f"^AV-{year}-"}}).count()
    return f"AV-{year}-{n + 1:04d}"


class HandoffIn(BaseModel):
    partner_id: str
    finding_ids: list[str] = Field(default_factory=list)
    note: Optional[str] = Field(default=None, max_length=2000)
    urgent: bool = False


class OpinionIn(BaseModel):
    verdict: Literal["validated", "changes_requested"]
    note: Optional[str] = Field(default=None, max_length=4000)


@router.get("/handoffs/partners")
async def list_partners(category: Optional[str] = None):
    return ranked_partners(category)


@router.post("/contract/{contract_id}/handoffs", status_code=201)
async def create_handoff(
    body: HandoffIn,
    contract: ContractDocument = Depends(require_contract_role(Role.EDITOR)),
    user: User = Depends(get_current_user),
):
    partner = partners().get(body.partner_id)
    if not partner:
        raise exceptions.NotFound(f"No partner {body.partner_id!r}.")
    contract_id = str(contract.id)
    if await LawyerHandoff.find_one({"contract_id": contract_id, "status": {"$in": [s.value for s in OPEN_STATUSES]}}):
        raise exceptions.HandoffConflict("Ce contrat est déjà chez un avocat partenaire.")

    now = datetime.now(timezone.utc)
    hours = 12 if body.urgent else partner["response_hours"]
    handoff = LawyerHandoff(
        org_id=contract.org_id or "", contract_id=contract_id, contract_name=contract.file_name,
        reference=await _reference(), partner_id=partner["id"], partner=partner,
        requested_by=str(user.id), requested_by_name=user.full_name, note=(body.note or "").strip() or None,
        urgent=body.urgent, findings=_snapshot(contract, body.finding_ids),
        score_at_handoff=contract.compliance_score, due_at=now + timedelta(hours=hours),
        events=[HandoffEvent(status=HandoffStatus.SENT, at=now, by=str(user.id),
                             label=f"Envoyé à {partner['name']}", note=(body.note or "").strip() or None)],
    )
    await handoff.insert()
    if contract.org_id:
        await log_activity(org_id=contract.org_id, actor_id=str(user.id), action_type="contract.handoff_sent",
                           target_type="contract", target_id=contract_id,
                           metadata={"reference": handoff.reference, "partner": partner["name"],
                                     "findings": len(handoff.findings)})
    return _view(handoff)


@router.get("/contract/{contract_id}/handoffs")
async def contract_handoffs(contract: ContractDocument = Depends(require_contract_role(Role.VIEWER))):
    items = await LawyerHandoff.find({"contract_id": str(contract.id)}).sort("-created_at").to_list()
    return [_view(h) for h in items]


@router.get("/handoffs")
async def org_handoffs(user: User = Depends(get_current_user)):
    """Every hand-off of the caller's organizations, newest activity first."""
    org_ids = [m.org_id for m in await Membership.find({"user_id": str(user.id)}).to_list()]
    items = await LawyerHandoff.find({"org_id": {"$in": org_ids}}).sort("-updated_at").to_list()
    return [_view(h) for h in items]


async def _handoff_for(handoff_id: str, user: User, role: Role) -> LawyerHandoff:
    from beanie import PydanticObjectId
    try:
        h = await LawyerHandoff.get(PydanticObjectId(handoff_id))
    except Exception:
        h = None
    if not h:
        raise exceptions.NotFound("Hand-off not found.")
    contract = await ContractDocument.get(PydanticObjectId(h.contract_id))
    if not contract:
        raise exceptions.NotFound("Contract not found.")
    await check_contract_access(contract, user, role)
    return h


async def _move(h: LawyerHandoff, status: HandoffStatus, label: str, by: Optional[str], note: Optional[str] = None):
    if h.status not in OPEN_STATUSES:
        raise exceptions.HandoffConflict("Ce dossier est clos.")
    now = datetime.now(timezone.utc)
    h.status = status
    h.events.append(HandoffEvent(status=status, at=now, by=by, label=label, note=note))
    h.updated_at = now
    await h.save()


@router.post("/handoffs/{handoff_id}/review")
async def mark_in_review(handoff_id: str, user: User = Depends(get_current_user)):
    """The lawyer opened the file (recorded from the partner's side, or by the
    client when the partner says so by phone or email)."""
    h = await _handoff_for(handoff_id, user, Role.EDITOR)
    if h.status != HandoffStatus.SENT:
        raise exceptions.HandoffConflict("Ce dossier n'attend plus d'ouverture.")
    await _move(h, HandoffStatus.IN_REVIEW, f"Ouvert par {h.partner['name']}", None)
    return _view(h)


@router.post("/handoffs/{handoff_id}/opinion")
async def record_opinion(handoff_id: str, body: OpinionIn, user: User = Depends(get_current_user)):
    h = await _handoff_for(handoff_id, user, Role.EDITOR)
    status = HandoffStatus(body.verdict)
    label = "Validé par l'avocat" if status == HandoffStatus.VALIDATED else "Modifications demandées"
    note = (body.note or "").strip() or None
    await _move(h, status, label, None, note)
    h.opinion = note
    await h.save()
    if h.org_id:
        await log_activity(org_id=h.org_id, actor_id=str(user.id), action_type="contract.handoff_opinion",
                           target_type="contract", target_id=h.contract_id,
                           metadata={"reference": h.reference, "verdict": status.value})
    return _view(h)


@router.post("/handoffs/{handoff_id}/cancel")
async def cancel_handoff(handoff_id: str, user: User = Depends(get_current_user)):
    h = await _handoff_for(handoff_id, user, Role.EDITOR)
    await _move(h, HandoffStatus.CANCELLED, "Demande retirée", str(user.id))
    return _view(h)

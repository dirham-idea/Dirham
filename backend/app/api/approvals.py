from typing import Optional

from beanie import PydanticObjectId
from fastapi import APIRouter, Body, Depends, HTTPException

from app.deps.deps import get_current_user
from app.deps.roles import require_contract_role
from app.models.approval import Approval, ApprovalStatus
from app.models.documentUploaded import ContractDocument
from app.models.notification import NotificationType
from app.models.organization import Role
from app.models.user import User
from app.services.activity import log_activity
from app.exceptions import UndecidedCriticalFindings
from app.models.review_round import ReviewRound
from app.services.approvals import assign_reviewer, decide, get_current_approval, undecided_critical
from app.models.contract_version import ContractVersion
from app.models.user import User as UserModel
from app.services.round_report import build_report, round_summary
from app.services.settings import get_org_settings
from app.services.notifications import create_notification
from app.services.organizations import get_user_role_in_org

router = APIRouter(prefix="/contract", tags=["Approvals"])
# Separate router (no contract_id in the path) for "my" approvals across
# every contract — mirrors contract_activity_router's split in api/activity.py.
my_approvals_router = APIRouter(prefix="/approvals", tags=["Approvals"])


def _approval_response(approval: Approval) -> dict:
    return {
        "id": str(approval.id),
        "contract_id": approval.contract_id,
        "reviewer_id": approval.reviewer_id,
        "assigned_by": approval.assigned_by,
        "status": approval.status.value,
        "comment": approval.comment,
        "created_at": approval.created_at.isoformat(),
        "decided_at": approval.decided_at.isoformat() if approval.decided_at else None,
        "version": approval.version,
        "superseded_by_version": approval.superseded_by_version,
    }


@router.get("/{contract_id}/approval")
async def get_approval(
    contract_id: PydanticObjectId,
    _contract: ContractDocument = Depends(require_contract_role(Role.VIEWER)),
):
    approval = await get_current_approval(str(contract_id))
    return _approval_response(approval) if approval else None


@router.post("/{contract_id}/approval/assign")
async def assign_approval_reviewer(
    contract_id: PydanticObjectId,
    reviewer_id: str = Body(..., embed=True),
    user: User = Depends(get_current_user),
    contract: ContractDocument = Depends(require_contract_role(Role.EDITOR)),
):
    org_id = getattr(contract, "org_id", None)
    if org_id:
        reviewer_role = await get_user_role_in_org(reviewer_id, org_id)
        if not reviewer_role:
            raise HTTPException(
                status_code=400, detail="Reviewer must be a member of this contract's org"
            )

    approval = await assign_reviewer(str(contract_id), reviewer_id, str(user.id), version=contract.version)

    if org_id:
        await log_activity(
            org_id=org_id,
            actor_id=str(user.id),
            action_type="approval.assigned",
            target_type="contract",
            target_id=str(contract_id),
            metadata={"reviewer_id": reviewer_id, "version": contract.version},
        )
    await create_notification(
        user_id=reviewer_id,
        type=NotificationType.REVIEWER_ASSIGNED,
        body=f'You were assigned to review "{contract.file_name}"',
        link=f"/contracts/{contract_id}",
    )
    return _approval_response(approval)


@router.put("/{contract_id}/approval/decide")
async def decide_approval(
    contract_id: PydanticObjectId,
    status: ApprovalStatus = Body(...),
    comment: Optional[str] = Body(None),
    user: User = Depends(get_current_user),
    contract: ContractDocument = Depends(require_contract_role(Role.VIEWER)),
):
    if status == ApprovalStatus.PENDING:
        raise HTTPException(status_code=400, detail="Decision must be approved or changes_requested")

    approval = await get_current_approval(str(contract_id))
    if not approval:
        raise HTTPException(status_code=404, detail="No approval assigned for this contract")

    org_id = getattr(contract, "org_id", None)
    # FR-REV-07: optionally, no approval while a critical finding of this
    # version is undecided. Only the assigned reviewer reaches it (below
    # refuses anyone else), but checking first keeps the 409 informative.
    if status == ApprovalStatus.APPROVED and org_id and approval.reviewer_id == str(user.id):
        org_settings = await get_org_settings(org_id)
        if org_settings.require_decisions_on_critical:
            missing = await undecided_critical(str(contract_id))
            if missing:
                raise UndecidedCriticalFindings(extra_details={"fingerprints": missing})

    updated = await decide(str(approval.id), str(user.id), status, comment)
    if not updated:
        raise HTTPException(
            status_code=403, detail="Only the assigned reviewer can decide, and only once"
        )

    if org_id:
        await log_activity(
            org_id=org_id,
            actor_id=str(user.id),
            action_type="approval.decided",
            target_type="contract",
            target_id=str(contract_id),
            metadata={"status": status.value, "version": updated.version or contract.version},
        )
    await create_notification(
        user_id=updated.assigned_by,
        type=NotificationType.APPROVAL_DECIDED,
        body=f'"{contract.file_name}" review: {status.value}',
        link=f"/contracts/{contract_id}",
    )
    return _approval_response(updated)


@router.get("/{contract_id}/rounds")
async def list_rounds(
    contract_id: PydanticObjectId,
    _contract: ContractDocument = Depends(require_contract_role(Role.VIEWER)),
):
    """FR-REV-07: the rounds timeline, oldest first. Each row carries the
    newer version's upload (date, author) and the approval decided on it,
    when there is one. Only the latest round per target version is kept
    (a version checked twice has two rounds)."""
    # _id breaks ties: Mongo keeps milliseconds, so two checks of one
    # version can share a computed_at.
    rounds = await ReviewRound.find(ReviewRound.contract_id == str(contract_id)).sort(
        "to_version", "-computed_at", "-_id"
    ).to_list()
    latest: dict[int, ReviewRound] = {}
    for r in rounds:
        latest.setdefault(r.to_version, r)
    versions = {
        v.version: v
        for v in await ContractVersion.find(
            ContractVersion.contract_id == str(contract_id),
            {"version": {"$in": list(latest)}},
        ).to_list()
    }
    approvals = await Approval.find(Approval.contract_id == str(contract_id)).sort("-created_at").to_list()
    author_ids = {v.author_id for v in versions.values() if v.author_id}
    names = {
        str(u.id): u.full_name or u.email
        for u in await UserModel.find({"_id": {"$in": [PydanticObjectId(a) for a in author_ids if PydanticObjectId.is_valid(a)]}}).to_list()
    }
    out = []
    for to_version, r in latest.items():
        row = round_summary(r)
        v = versions.get(to_version)
        row["uploaded_at"] = v.created_at.isoformat() if v and getattr(v, "created_at", None) else None
        row["uploaded_by"] = names.get(v.author_id) if v else None
        approval = next((a for a in approvals if a.version == to_version), None)
        row["approval_status"] = approval.status.value if approval else None
        out.append(row)
    return out


@router.get("/{contract_id}/rounds/latest")
async def get_latest_round_report(
    contract_id: PydanticObjectId,
    _contract: ContractDocument = Depends(require_contract_role(Role.VIEWER)),
):
    """The newest round, or null before a second version was checked."""
    round_ = await ReviewRound.find(ReviewRound.contract_id == str(contract_id)).sort(
        "-to_version", "-computed_at"
    ).first_or_none()
    return build_report(round_) if round_ else None


@router.get("/{contract_id}/rounds/{to_version}")
async def get_round_report(
    contract_id: PydanticObjectId,
    to_version: int,
    _contract: ContractDocument = Depends(require_contract_role(Role.VIEWER)),
):
    """FR-REV-07: the latest round that ended at `to_version`, as a report
    shown next to the approval action. 404 when no round ended there."""
    round_ = await ReviewRound.find(
        ReviewRound.contract_id == str(contract_id), ReviewRound.to_version == to_version
    ).sort("-computed_at", "-_id").first_or_none()
    if round_ is None:
        raise HTTPException(status_code=404, detail="No review round ends at this version")
    return build_report(round_)


@my_approvals_router.get("/mine/pending-count")
async def get_my_pending_approvals_count(user: User = Depends(get_current_user)):
    """Real data for the profile page's "Pending Approvals" stat — every
    approval assigned to me, across every contract, still awaiting my
    decision."""
    count = await Approval.find(
        Approval.reviewer_id == str(user.id), Approval.status == ApprovalStatus.PENDING
    ).count()
    return {"count": count}

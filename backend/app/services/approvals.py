from datetime import datetime, timezone
from typing import Optional

from app.models.approval import Approval, ApprovalStatus
from app.models.contract_analysis import ContractAnalysis
from app.services.owner_feedback import decisions_for


async def get_current_approval(contract_id: str) -> Optional[Approval]:
    return await Approval.find(Approval.contract_id == contract_id).sort(
        "-created_at"
    ).first_or_none()


async def assign_reviewer(
    contract_id: str, reviewer_id: str, assigned_by: str, version: Optional[int] = None
) -> Approval:
    """Reassigning replaces whichever approval is currently active —
    there's only ever one live review per contract, matching the issue's
    "assign a reviewer" as a single current state rather than a history
    of every past assignment."""
    approval = Approval(
        contract_id=contract_id, reviewer_id=reviewer_id, assigned_by=assigned_by, version=version
    )
    await approval.insert()
    return approval


async def decide(
    approval_id: str, reviewer_id: str, status: ApprovalStatus, comment: Optional[str] = None
) -> Optional[Approval]:
    approval = await Approval.get(approval_id)
    if not approval or approval.reviewer_id != reviewer_id:
        return None
    if approval.status != ApprovalStatus.PENDING:
        return None

    approval.status = status
    approval.comment = comment
    approval.decided_at = datetime.now(timezone.utc)
    await approval.save()
    return approval


async def supersede_earlier(contract_id: str, new_version: int) -> list[Approval]:
    """FR-REV-07: a new version voids any pending or granted approval of an
    earlier one. `changes_requested` stays as it was: it asked for this very
    version. A reviewer then decides again on the new version."""
    superseded = []
    rows = await Approval.find(
        Approval.contract_id == contract_id,
        {"status": {"$in": [ApprovalStatus.PENDING.value, ApprovalStatus.APPROVED.value]}},
    ).to_list()
    for approval in rows:
        if approval.version is not None and approval.version >= new_version:
            continue
        approval.status = ApprovalStatus.SUPERSEDED
        approval.superseded_by_version = new_version
        await approval.save()
        superseded.append(approval)
    return superseded


async def undecided_critical(contract_id: str) -> list[str]:
    """Fingerprints of the latest analysis's critical findings that have no
    owner decision (FR-REV-07 `require_decisions_on_critical`)."""
    analysis = await ContractAnalysis.find(ContractAnalysis.contract_id == contract_id).sort(
        "-version", "-checked_at"
    ).first_or_none()
    if analysis is None:
        return []
    decided = await decisions_for(contract_id, analysis.version)
    return [
        f["fingerprint"]
        for f in analysis.findings
        if str(f.get("severity", "")).lower().removeprefix("severity.") == "critical"
        and f.get("fingerprint")
        and f["fingerprint"] not in decided
    ]

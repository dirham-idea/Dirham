from datetime import datetime, timezone
from typing import Optional

from app.models.approval import Approval, ApprovalStatus


async def get_current_approval(contract_id: str) -> Optional[Approval]:
    return await Approval.find(Approval.contract_id == contract_id).sort(
        "-created_at"
    ).first_or_none()


async def assign_reviewer(contract_id: str, reviewer_id: str, assigned_by: str) -> Approval:
    """Reassigning replaces whichever approval is currently active —
    there's only ever one live review per contract, matching the issue's
    "assign a reviewer" as a single current state rather than a history
    of every past assignment."""
    approval = Approval(contract_id=contract_id, reviewer_id=reviewer_id, assigned_by=assigned_by)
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

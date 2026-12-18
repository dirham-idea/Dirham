from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from beanie import Document
from pydantic import Field


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    CHANGES_REQUESTED = "changes_requested"
    # FR-REV-07: a later version was uploaded; this decision no longer applies.
    SUPERSEDED = "superseded"


class Approval(Document):
    contract_id: str
    reviewer_id: str
    assigned_by: str
    status: ApprovalStatus = ApprovalStatus.PENDING
    comment: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    decided_at: Optional[datetime] = None
    # FR-REV-07: the contract version under review. Older approvals have
    # none and apply to the version current when they were decided.
    version: Optional[int] = None
    superseded_by_version: Optional[int] = None

    class Settings:
        name = "approvals"

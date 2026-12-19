from datetime import datetime, timezone
from enum import Enum
from typing import Optional

import pymongo
from beanie import Document
from pydantic import BaseModel, Field


def _now() -> datetime:
    return datetime.now(timezone.utc)


class HandoffStatus(str, Enum):
    SENT = "sent"                    # in the partner's queue
    IN_REVIEW = "in_review"          # the lawyer opened it
    VALIDATED = "validated"          # opinion: the contract can go ahead
    CHANGES_REQUESTED = "changes_requested"  # opinion: fix before signing
    CANCELLED = "cancelled"


OPEN_STATUSES = (HandoffStatus.SENT, HandoffStatus.IN_REVIEW)


class HandoffEvent(BaseModel):
    status: HandoffStatus
    at: datetime = Field(default_factory=_now)
    by: Optional[str] = None      # user id, or None for the partner side
    label: str
    note: Optional[str] = None


class HandoffFinding(BaseModel):
    """The finding as it stood when it was sent: the lawyer reviews what the
    client saw, even if a later check changes the contract's findings."""
    finding_id: str
    title: str
    severity: str
    articles: list[str] = Field(default_factory=list)


class LawyerHandoff(Document):
    """A contract sent to a partner lawyer for validation (Law 13-07: Dirham
    is a document tool, the legal opinion is the lawyer's). Not a business
    status of the contract: the contract stays where it is while it waits."""
    org_id: str
    contract_id: str
    contract_name: str
    reference: str
    partner_id: str
    partner: dict                       # snapshot of the directory entry
    requested_by: str
    requested_by_name: Optional[str] = None
    note: Optional[str] = None
    urgent: bool = False
    findings: list[HandoffFinding] = Field(default_factory=list)
    score_at_handoff: Optional[float] = None
    status: HandoffStatus = HandoffStatus.SENT
    events: list[HandoffEvent] = Field(default_factory=list)
    opinion: Optional[str] = None
    due_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)

    class Settings:
        name = "lawyer_handoffs"
        indexes = [
            pymongo.IndexModel([("contract_id", pymongo.ASCENDING), ("created_at", pymongo.DESCENDING)]),
            pymongo.IndexModel([("org_id", pymongo.ASCENDING), ("updated_at", pymongo.DESCENDING)]),
        ]

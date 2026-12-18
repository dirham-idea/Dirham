from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from beanie import Document
from pydantic import BaseModel, Field
from pymongo import ASCENDING, IndexModel


class DecisionKind(str, Enum):
    MUST_FIX = "must_fix"
    ACCEPTABLE = "acceptable"
    NEGOTIATE = "negotiate"
    FALSE_POSITIVE = "false_positive"


# A decision that sets a finding aside: it needs a reason (FR-REV-05), and
# the finding coming back later is a regression (FR-REV-03).
DISMISSING = {DecisionKind.ACCEPTABLE, DecisionKind.FALSE_POSITIVE}


class FindingDecision(Document):
    """The owner's decision on one finding of one analysed version
    (FR-REV-05), keyed by the finding's fingerprint (#78), never by its
    per-run finding_id. It never changes the finding itself, and it is never
    put in a prompt: the next version is analysed from scratch.

    Holds the owner's own words, so it belongs in the contract deletion
    cascade and retention once that work exists."""

    org_id: Optional[str] = None
    contract_id: str
    version: int
    fingerprint: str
    decision: DecisionKind
    justification: Optional[str] = None
    author_id: str
    author_name: Optional[str] = None
    # Set when the round reconciliation copied it from an earlier version
    # whose finding is `carried` (same clause text, same finding).
    carried_from_version: Optional[int] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "finding_decisions"
        indexes = [IndexModel([("contract_id", ASCENDING), ("version", ASCENDING), ("fingerprint", ASCENDING)], unique=True)]


class BoundOp(str, Enum):
    LT = "<"
    LTE = "<="
    EQ = "=="
    GTE = ">="
    GT = ">"


class RequirementBound(BaseModel):
    """A numeric expectation on one contract fact (FR-LAW-13 keys), e.g.
    trial_period <= 6 months."""

    fact: str
    op: BoundOp
    value: float
    unit: Optional[str] = Field(None, max_length=20)


class OwnerRequirement(Document):
    """What the owner expects from the next version (FR-REV-06). Structured
    and short on purpose: when #80 checks it, `expected` is data in the
    prompt, never an instruction.

    Holds the owner's own words, so it belongs in the contract deletion
    cascade and retention once that work exists."""

    org_id: Optional[str] = None
    contract_id: str
    # Written while the contract is at version n, for whatever version
    # comes next: a round from version n to any later one checks it.
    for_version: int
    target_clause_id: Optional[str] = None
    target_topic: Optional[str] = None
    expected: str
    bound: Optional[RequirementBound] = None
    author_id: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "owner_requirements"
        indexes = [IndexModel([("contract_id", ASCENDING), ("for_version", ASCENDING)])]

from datetime import datetime, timezone
from typing import Any, Optional

from beanie import Document
from pydantic import Field
from pymongo import ASCENDING, DESCENDING, IndexModel


class ReviewRound(Document):
    """One review round (FR-REV-03/04/07): the analysis of a new version
    reconciled with the previous version's, by `services/round_reconciliation`.
    Written at the end of each compliance check that has an earlier version's
    analysis to compare with.

    `comparable` is False when the previous analysis has no clause snapshot
    (made before FR-REV-02): the round says so in `reason`, and every finding
    is `new` (PRD §12). `status` is `failed` with `error` when reconciliation
    itself broke, so a missing round is never mistaken for "nothing changed".

    Holds clause text, so it belongs in the contract deletion cascade and
    retention once that work exists."""

    contract_id: str
    org_id: Optional[str] = None
    from_version: int
    to_version: int
    from_analysis_id: Optional[str] = None
    to_analysis_id: Optional[str] = None
    status: str = "done"
    error: Optional[str] = None
    comparable: bool = True
    reason: Optional[str] = None
    findings: list[dict[str, Any]] = Field(default_factory=list)
    clause_changes: list[dict[str, Any]] = Field(default_factory=list)
    unrequested_changes: list[dict[str, Any]] = Field(default_factory=list)
    counts: dict[str, int] = Field(default_factory=dict)
    # FR-REV-06 (#80): one result per owner requirement written for this
    # round, and how the check went: `done`, `failed` (every result that
    # needed the model is `not_checked`) or `none` (no requirements).
    requirement_results: list[dict[str, Any]] = Field(default_factory=list)
    requirement_check: dict[str, Any] = Field(default_factory=dict)
    computed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "review_rounds"
        indexes = [IndexModel([("contract_id", ASCENDING), ("to_version", DESCENDING), ("computed_at", DESCENDING)])]

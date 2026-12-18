from datetime import datetime, timezone
from typing import Any, Optional

from beanie import Document
from pydantic import Field
from pymongo import ASCENDING, DESCENDING, IndexModel


class ContractAnalysis(Document):
    """One compliance check of one contract version (FR-REV-02). Written by
    the compliance job in addition to the latest-analysis fields on the
    contract, which the UI keeps reading, so a re-check never erases the
    analysis of an earlier version.

    A separate collection rather than a field on ContractVersion: a version
    record is written per save, an analysis per check (a version can be
    checked several times, or never), and findings with law results are too
    large to embed in every version row.

    Holds contract text and findings, so it belongs in the contract deletion
    cascade and retention once that work exists."""

    contract_id: str
    org_id: Optional[str] = None
    version: int
    job_id: Optional[str] = None
    checked_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    policy_ids: list[str] = Field(default_factory=list)
    findings: list[dict[str, Any]] = Field(default_factory=list)
    compliance_score: Optional[float] = None
    compliance_score_version: Optional[int] = None
    metrics: dict[str, Any] = Field(default_factory=dict)
    executive_summary: Optional[str] = None
    recommendation: Optional[str] = None
    required_actions: list[str] = Field(default_factory=list)
    failed_checks: list[Any] = Field(default_factory=list)
    law_check: Optional[dict[str, Any]] = None
    policy_check: Optional[dict[str, Any]] = None
    facts: Optional[dict[str, Any]] = None
    # The clauses these findings were computed on (FR-REV-03): the next
    # round matches its clauses against these. None on analyses stored
    # before review rounds existed.
    clauses_snapshot: Optional[list[dict[str, Any]]] = None

    class Settings:
        name = "contract_analyses"
        indexes = [
            IndexModel([("contract_id", ASCENDING), ("version", DESCENDING), ("checked_at", DESCENDING)]),
        ]

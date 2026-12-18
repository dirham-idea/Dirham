from datetime import datetime, timezone
from enum import Enum
from typing import Any, List, Optional

from beanie import Document
from pydantic import Field


class JobType(str, Enum):
    EXTRACT_CLAUSES = "extract_clauses"
    COMPLIANCE_CHECK = "compliance_check"
    DISCOVER_POLICIES = "discover_policies"
    # FR-REV-06: re-run the requirement check of a contract's latest round.
    REQUIREMENT_CHECK = "requirement_check"
    # Dirham Lawyer: read a case's intake note (params.case_id).
    ANALYZE_INTAKE = "analyze_intake"
    LAW_DOMAIN = "law_domain"  # FR-FIELD-05: re-run one law domain (params.domain)
    LAW_SUMMARY = "law_summary"  # FR-FIELD-06: write the law report's summary again


class JobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class ProcessingJob(Document):
    # None for jobs that aren't about a contract (DISCOVER_POLICIES); those
    # are authorized by created_by instead of the contract's org.
    contract_id: Optional[str] = None
    job_type: JobType
    status: JobStatus = JobStatus.PENDING
    progress: int = 0
    stage_message: Optional[str] = None
    result: Optional[dict[str, Any]] = None
    error: Optional[str] = None
    # Only set for COMPLIANCE_CHECK jobs when the caller scoped the check to
    # specific saved policies instead of the (unscoped) global knowledge base.
    policy_ids: Optional[List[str]] = None
    # Session email of the requester, and the job's own inputs, for jobs
    # with no contract to hang them on (DISCOVER_POLICIES: country, policy_type).
    created_by: Optional[str] = None
    params: Optional[dict[str, Any]] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "processing_jobs"

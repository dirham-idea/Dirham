from datetime import datetime, timezone
from enum import Enum
from typing import Any, List, Optional

from beanie import Document
from pydantic import Field


class JobType(str, Enum):
    EXTRACT_CLAUSES = "extract_clauses"
    COMPLIANCE_CHECK = "compliance_check"


class JobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class ProcessingJob(Document):
    contract_id: str
    job_type: JobType
    status: JobStatus = JobStatus.PENDING
    progress: int = 0
    stage_message: Optional[str] = None
    result: Optional[dict[str, Any]] = None
    error: Optional[str] = None
    # Only set for COMPLIANCE_CHECK jobs when the caller scoped the check to
    # specific saved policies instead of the (unscoped) global knowledge base.
    policy_ids: Optional[List[str]] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "processing_jobs"

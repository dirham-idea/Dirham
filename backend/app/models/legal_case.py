from datetime import datetime, timezone
from enum import Enum
from typing import Optional

import pymongo
from beanie import Document
from pydantic import BaseModel, Field


def _now() -> datetime:
    return datetime.now(timezone.utc)


class CaseStatus(str, Enum):
    INTAKE = "intake"   # the first meeting is being captured and reviewed
    OPENED = "opened"   # a chantier and its documents exist


class AnalysisStatus(str, Enum):
    NONE = "none"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class Highlight(BaseModel):
    """A span of `intake_text` the lawyer should look at. `start`/`end` are
    offsets into the text as it was analyzed: code finds the model's quote in
    the text, so a highlight always points at words that are really there."""
    start: int
    end: int
    kind: str                     # party | date | amount | place | claim | fact | reference
    field: Optional[str] = None   # a catalog field key it fills, if any
    value: Optional[str] = None
    label: Optional[str] = None


class Recording(BaseModel):
    """A meeting recording the app sent, kept in MinIO (documents bucket,
    `meetings/` prefix). Its transcript is appended to `intake_text`."""
    object_name: str
    filename: str
    content_type: str
    size: int
    language: Optional[str] = None   # fr | ar | None (detected)
    transcribed: bool = False
    created_at: datetime = Field(default_factory=_now)


class IntakeAnalysis(BaseModel):
    status: AnalysisStatus = AnalysisStatus.NONE
    # While running: "transcribing" (a recording to text) then "reading".
    stage: Optional[str] = None
    job_id: Optional[str] = None
    error: Optional[str] = None
    suggested_case_type: Optional[str] = None
    # Highlights whose quote was not found in the text, so were dropped.
    dropped: int = 0
    updated_at: Optional[datetime] = None


class TranscriptLine(BaseModel):
    """One finished sentence of a live interview. `speaker` is known only in
    the demo (the agent lawyer vs the client); live listening has one stream."""
    speaker: Optional[str] = None   # lawyer | client | None
    text: str
    at: datetime = Field(default_factory=_now)


class LiveQuestion(BaseModel):
    """A follow-up question the live reader proposed (template questions for
    missing facts are derived from the catalog, not stored)."""
    id: str
    question: str
    status: str = "open"   # open | asked | answered


class LegalCase(Document):
    """A lawyer's case, from the first meeting with the client (Dirham Lawyer).
    Opening it creates a Project (the chantier) whose client is `client_name`,
    plus one ContractDocument per document of its case type."""
    org_id: str
    created_by: str
    client_name: str
    case_type: Optional[str] = None   # a slug of services/legal_case_catalog.py
    intake_text: str = ""
    highlights: list[Highlight] = Field(default_factory=list)
    # Catalog field key -> value, confirmed or typed by the lawyer.
    fields: dict[str, str] = Field(default_factory=dict)
    analysis: IntakeAnalysis = Field(default_factory=IntakeAnalysis)
    # Live interview: the transcript, who filled each field ("ai" | "lawyer")
    # and the words an AI fill came from, the AI's follow-up questions, and
    # the template fields the lawyer has asked about but not had answered.
    transcript: list[TranscriptLine] = Field(default_factory=list)
    field_sources: dict[str, str] = Field(default_factory=dict)
    field_quotes: dict[str, str] = Field(default_factory=dict)
    live_questions: list[LiveQuestion] = Field(default_factory=list)
    asked_fields: list[str] = Field(default_factory=list)
    alerts: list[str] = Field(default_factory=list)
    live_read_count: int = 0
    recordings: list[Recording] = Field(default_factory=list)
    status: CaseStatus = CaseStatus.INTAKE
    project_id: Optional[str] = None
    document_ids: list[str] = Field(default_factory=list)
    opened_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)

    class Settings:
        name = "legal_cases"
        indexes = [pymongo.IndexModel([("org_id", pymongo.ASCENDING), ("updated_at", pymongo.DESCENDING)])]

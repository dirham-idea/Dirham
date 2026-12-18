from datetime import datetime, timezone
from typing import Any, Optional

from beanie import Document
from pydantic import BaseModel, Field


class ClauseSnapshot(BaseModel):
    """One clause as it stood at a version (FR-REV-02). `text_hash` is the
    SHA-256 of the normalized text, so a whitespace, case or diacritics-only
    change does not count as a changed clause between versions."""

    clause_id: str
    heading: Optional[str] = None
    text: str
    text_hash: str


class ContractVersion(Document):
    """One immutable snapshot per contract save (FR-AUD-02). Written
    alongside the existing activity hash chain (services/activity.py),
    not instead of it: the chain covers the generic cross-domain feed,
    this holds the structured per-version record (content hash, author,
    diff) the Versions tab actually needs to render without fabricating
    anything."""

    contract_id: str
    version: int
    content_hash: str
    author_id: str
    diff_summary: dict[str, Any] = Field(default_factory=dict)
    changed_fields: list[str] = Field(default_factory=list)
    # FR-REV-01: set only on a version uploaded as a new review round
    # (`source="upload"`). `file_id` is the file that became current at this
    # version (None for pasted text), `previous_file_id` the one it replaced,
    # so every earlier upload stays reachable and is never overwritten.
    # Optional, so records written before this need no migration.
    source: Optional[str] = None
    file_id: Optional[str] = None
    file_name: Optional[str] = None
    previous_file_id: Optional[str] = None
    previous_file_name: Optional[str] = None
    # FR-REV-02: the clauses as they stood at this version, once extraction
    # has run on it. None on versions recorded before this existed, and on
    # a content edit or upload until extraction runs again.
    clauses_snapshot: Optional[list[ClauseSnapshot]] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "contract_versions"

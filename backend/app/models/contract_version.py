from datetime import datetime, timezone
from typing import Any, Optional

from beanie import Document
from pydantic import Field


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
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "contract_versions"

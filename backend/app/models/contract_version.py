from datetime import datetime, timezone
from typing import Any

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
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "contract_versions"

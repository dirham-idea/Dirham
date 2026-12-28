from datetime import datetime, timezone

import pymongo
from beanie import Document
from pydantic import Field


class VaultDocument(Document):
    """A finished PDF another application deposited with an org's API key
    (FR-INT-05). Immutable: a changed file is a new deposit, never an
    overwrite. The bytes live in MinIO (documents bucket, `vault/` prefix)."""

    org_id: str
    external_ref: str
    doc_type: str
    title: str
    sha256: str
    size: int
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def object_name(self) -> str:
        return f"{self.org_id}/{self.sha256}"

    class Settings:
        name = "vault_documents"
        indexes = [
            pymongo.IndexModel(
                [("org_id", 1), ("external_ref", 1), ("sha256", 1)], unique=True
            ),
        ]

from datetime import datetime, timezone
from typing import Optional

from beanie import Document
from pydantic import Field


class Comment(Document):
    contract_id: str
    author_id: str
    text: str
    # None means the comment is on the contract as a whole rather than a
    # specific clause.
    clause_id: Optional[str] = None
    resolved: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "comments"

from datetime import datetime, timezone
from typing import List, Optional

import pymongo
from beanie import Document
from pydantic import Field


def _now() -> datetime:
    return datetime.now(timezone.utc)


class LawyerProfile(Document):
    """A lawyer's listing in the directory (FR-LAW-19), written by the lawyer
    themself from their own account: one per user. Nothing here is seeded or
    scraped, so an empty directory stays empty.

    `bar_verified` is only ever set by a Derham operator after checking the
    bar membership; until then the UI says the membership is self-declared."""

    user_id: str
    full_name: str
    bar: str                       # e.g. "Barreau d'Alger"
    bar_number: Optional[str] = None
    wilaya: str
    domains: List[str] = Field(default_factory=list)    # law domain slugs (domains.yaml)
    languages: List[str] = Field(default_factory=list)  # ar, fr, en, ber
    bio: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    website: Optional[str] = None
    published: bool = True
    bar_verified: bool = False
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)

    class Settings:
        name = "lawyer_profiles"
        indexes = [
            pymongo.IndexModel([("user_id", pymongo.ASCENDING)], unique=True),
            [("published", pymongo.ASCENDING), ("domains", pymongo.ASCENDING), ("wilaya", pymongo.ASCENDING)],
        ]

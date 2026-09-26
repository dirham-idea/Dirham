from datetime import datetime, timezone
from enum import Enum

from beanie import Document
from pydantic import Field


class Role(str, Enum):
    ADMIN = "admin"
    EDITOR = "editor"
    VIEWER = "viewer"


# Higher rank = more permissions. Used by role_at_least() for "at least X"
# checks rather than exact-match, since ADMIN should be able to do anything
# EDITOR can.
_ROLE_RANK = {Role.VIEWER: 0, Role.EDITOR: 1, Role.ADMIN: 2}


def role_at_least(role: Role, minimum: Role) -> bool:
    return _ROLE_RANK[role] >= _ROLE_RANK[minimum]


class Organization(Document):
    name: str
    created_by: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "organizations"


class Membership(Document):
    user_id: str
    org_id: str
    role: Role = Role.ADMIN
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "memberships"

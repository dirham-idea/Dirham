from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from beanie import Document
from pydantic import Field


class NotificationType(str, Enum):
    MENTION = "mention"
    CONTRACT_STATUS_CHANGED = "contract_status_changed"
    MEMBER_INVITED = "member_invited"
    MEMBER_ROLE_CHANGED = "member_role_changed"
    REVIEWER_ASSIGNED = "reviewer_assigned"
    APPROVAL_DECIDED = "approval_decided"


class Notification(Document):
    user_id: str
    type: NotificationType
    body: str
    # Deep link the frontend can route to, e.g. "/contracts/{id}"
    link: Optional[str] = None
    read: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "notifications"


# One preferences document per user; a missing document means "use
# defaults" rather than "opted out of everything" — see
# get_preferences() in services/notifications.py.
class NotificationPreferences(Document):
    user_id: str
    contract_updates: bool = True
    policy_changes: bool = True
    approval_requests: bool = True
    weekly_summary: bool = True

    class Settings:
        name = "notification_preferences"


# Maps each NotificationType to the preference flag that gates it. Types
# not listed here (currently none) are always delivered.
TYPE_TO_PREFERENCE = {
    NotificationType.MENTION: "contract_updates",
    NotificationType.CONTRACT_STATUS_CHANGED: "contract_updates",
    NotificationType.MEMBER_INVITED: "contract_updates",
    NotificationType.MEMBER_ROLE_CHANGED: "contract_updates",
    NotificationType.REVIEWER_ASSIGNED: "approval_requests",
    NotificationType.APPROVAL_DECIDED: "approval_requests",
}

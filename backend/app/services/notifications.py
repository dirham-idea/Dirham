import re
from typing import Optional

from beanie import PydanticObjectId
from beanie.operators import In

from app.models.notification import (
    TYPE_TO_PREFERENCE,
    Notification,
    NotificationPreferences,
    NotificationType,
)
from app.models.organization import Membership
from app.models.user import User

MENTION_RE = re.compile(r"@([a-zA-Z0-9_.]+)")


async def get_preferences(user_id: str) -> NotificationPreferences:
    """A missing document means defaults, not opted-out — see the model's
    field defaults, which this mirrors for a user who never touched the
    Notifications settings tab."""
    prefs = await NotificationPreferences.find_one(NotificationPreferences.user_id == user_id)
    return prefs or NotificationPreferences(user_id=user_id)


async def update_preferences(user_id: str, **fields) -> NotificationPreferences:
    prefs = await NotificationPreferences.find_one(NotificationPreferences.user_id == user_id)
    if not prefs:
        prefs = NotificationPreferences(user_id=user_id)
    for key, value in fields.items():
        if value is not None:
            setattr(prefs, key, value)
    await prefs.save()
    return prefs


async def create_notification(
    user_id: str, type: NotificationType, body: str, link: Optional[str] = None
) -> Optional[Notification]:
    """Returns None (and doesn't create anything) if the user has turned
    off the preference category this notification type maps to."""
    preference_field = TYPE_TO_PREFERENCE.get(type)
    if preference_field:
        prefs = await get_preferences(user_id)
        if not getattr(prefs, preference_field):
            return None

    notification = Notification(user_id=user_id, type=type, body=body, link=link)
    await notification.insert()
    return notification


async def get_inbox(user_id: str, skip: int = 0, limit: int = 50) -> list[Notification]:
    return await Notification.find(Notification.user_id == user_id).sort(
        "-created_at"
    ).skip(skip).limit(limit).to_list()


async def get_unread_count(user_id: str) -> int:
    return await Notification.find(
        Notification.user_id == user_id, Notification.read == False  # noqa: E712
    ).count()


async def mark_read(user_id: str, notification_id: str) -> Optional[Notification]:
    notification = await Notification.get(notification_id)
    if not notification or notification.user_id != user_id:
        return None
    notification.read = True
    await notification.save()
    return notification


async def mark_all_read(user_id: str) -> int:
    notifications = await Notification.find(
        Notification.user_id == user_id, Notification.read == False  # noqa: E712
    ).to_list()
    for n in notifications:
        n.read = True
        await n.save()
    return len(notifications)


def extract_mentions(text: str) -> list[str]:
    """Returns the raw @handles found in text, e.g. "@jane.doe" -> "jane.doe"."""
    return MENTION_RE.findall(text)


def _handle_matches(handle: str, user: User) -> bool:
    handle = handle.lower()
    email_local = user.email.split("@")[0].lower()
    name_slug = user.full_name.lower().replace(" ", ".")
    return handle == email_local or handle == name_slug


async def notify_mentions(
    text: str, org_id: str, contract_id: str, actor_id: str
) -> list[Notification]:
    """
    Detects @handles in a comment, resolves each against the contract's
    org membership (an @mention only notifies people who actually have
    access to the contract), and creates a notification for each real
    match. Mentioning yourself is a no-op.
    """
    handles = extract_mentions(text)
    if not handles:
        return []

    memberships = await Membership.find(Membership.org_id == org_id).to_list()
    member_ids = [m.user_id for m in memberships if m.user_id != actor_id]
    if not member_ids:
        return []

    candidates = await User.find(
        In(User.id, [PydanticObjectId(uid) for uid in member_ids])
    ).to_list()

    created = []
    for handle in set(h.lower() for h in handles):
        for user in candidates:
            if _handle_matches(handle, user):
                notification = await create_notification(
                    user_id=str(user.id),
                    type=NotificationType.MENTION,
                    body=f"You were mentioned in a comment",
                    link=f"/contracts/{contract_id}",
                )
                if notification:
                    created.append(notification)
                break
    return created

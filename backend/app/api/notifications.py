from typing import Optional

from beanie import PydanticObjectId
from fastapi import APIRouter, Body, Depends, HTTPException

from app.deps.deps import get_current_user
from app.models.notification import Notification, NotificationPreferences
from app.models.user import User
from app.services.notifications import (
    get_inbox,
    get_preferences,
    get_unread_count,
    mark_all_read,
    mark_read,
    update_preferences,
)

router = APIRouter(prefix="/notifications", tags=["Notifications"])


def _notification_response(n: Notification) -> dict:
    return {
        "id": str(n.id),
        "type": n.type.value,
        "body": n.body,
        "link": n.link,
        "read": n.read,
        "created_at": n.created_at.isoformat(),
    }


def _preferences_response(p: NotificationPreferences) -> dict:
    return {
        "contract_updates": p.contract_updates,
        "policy_changes": p.policy_changes,
        "approval_requests": p.approval_requests,
        "weekly_summary": p.weekly_summary,
    }


@router.get("/")
async def list_notifications(user: User = Depends(get_current_user)):
    notifications = await get_inbox(str(user.id))
    return {
        "notifications": [_notification_response(n) for n in notifications],
        "unread_count": await get_unread_count(str(user.id)),
    }


@router.put("/{notification_id}/read")
async def read_notification(
    notification_id: PydanticObjectId, user: User = Depends(get_current_user)
):
    notification = await mark_read(str(user.id), str(notification_id))
    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")
    return _notification_response(notification)


@router.put("/read-all")
async def read_all_notifications(user: User = Depends(get_current_user)):
    count = await mark_all_read(str(user.id))
    return {"marked_read": count}


@router.get("/preferences")
async def get_notification_preferences(user: User = Depends(get_current_user)):
    prefs = await get_preferences(str(user.id))
    return _preferences_response(prefs)


@router.put("/preferences")
async def update_notification_preferences(
    contract_updates: Optional[bool] = Body(None),
    policy_changes: Optional[bool] = Body(None),
    approval_requests: Optional[bool] = Body(None),
    weekly_summary: Optional[bool] = Body(None),
    user: User = Depends(get_current_user),
):
    prefs = await update_preferences(
        str(user.id),
        contract_updates=contract_updates,
        policy_changes=policy_changes,
        approval_requests=approval_requests,
        weekly_summary=weekly_summary,
    )
    return _preferences_response(prefs)

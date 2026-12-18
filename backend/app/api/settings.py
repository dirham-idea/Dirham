from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.deps.deps import get_current_user
from app.models.organization import Role
from app.models.user import User
from app.services.activity import log_activity
from app.services.organizations import get_or_create_personal_org, get_user_role_in_org
from app.services.settings import (
    UNSET,
    get_org_settings,
    get_user_settings,
    update_org_settings,
    update_user_settings,
)

router = APIRouter(prefix="/settings", tags=["Settings"])


def _user_settings_response(settings) -> dict:
    return {"language": settings.language, "timezone": settings.timezone}


def _org_settings_response(settings) -> dict:
    return {
        "default_policy_id": settings.default_policy_id,
        "approval_workflow": settings.approval_workflow,
        "retention_days": settings.retention_days,
        "require_decisions_on_critical": settings.require_decisions_on_critical,
    }


class UserSettingsUpdate(BaseModel):
    language: Optional[str] = None
    timezone: Optional[str] = None


class OrgSettingsUpdate(BaseModel):
    default_policy_id: Optional[str] = None
    approval_workflow: Optional[str] = None
    retention_days: Optional[int] = None
    require_decisions_on_critical: Optional[bool] = None


@router.get("/me")
async def get_my_settings(user: User = Depends(get_current_user)):
    settings = await get_user_settings(str(user.id))
    return _user_settings_response(settings)


@router.patch("/me")
async def patch_my_settings(
    payload: UserSettingsUpdate, user: User = Depends(get_current_user)
):
    settings = await update_user_settings(
        str(user.id), language=payload.language, timezone=payload.timezone
    )

    org = await get_or_create_personal_org(str(user.id), user.full_name)
    await log_activity(
        org_id=str(org.id),
        actor_id=str(user.id),
        action_type="settings.user_updated",
        target_type="user",
        target_id=str(user.id),
        metadata=payload.model_dump(exclude_unset=True),
    )
    return _user_settings_response(settings)


@router.get("/org")
async def get_my_org_settings(user: User = Depends(get_current_user)):
    # Readable by any org member (issue #21: "non-admins see the org
    # defaults read-only") — only the PATCH below is Admin-gated.
    org = await get_or_create_personal_org(str(user.id), user.full_name)
    settings = await get_org_settings(str(org.id))
    return _org_settings_response(settings)


@router.patch("/org")
async def patch_my_org_settings(
    payload: OrgSettingsUpdate, user: User = Depends(get_current_user)
):
    org = await get_or_create_personal_org(str(user.id), user.full_name)
    role = await get_user_role_in_org(str(user.id), str(org.id))
    if role != Role.ADMIN:
        raise HTTPException(status_code=403, detail="Requires admin role")

    fields = payload.model_dump(exclude_unset=True)
    settings = await update_org_settings(
        str(org.id),
        caller_email=user.email,
        default_policy_id=fields.get("default_policy_id", UNSET),
        approval_workflow=fields.get("approval_workflow"),
        retention_days=fields.get("retention_days"),
        require_decisions_on_critical=fields.get("require_decisions_on_critical"),
    )

    await log_activity(
        org_id=str(org.id),
        actor_id=str(user.id),
        action_type="settings.org_updated",
        target_type="organization",
        target_id=str(org.id),
        metadata=fields,
    )
    return _org_settings_response(settings)

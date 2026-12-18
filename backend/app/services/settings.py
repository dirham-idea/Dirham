from typing import Optional

from app.exceptions import ValidationError
from app.models.policy import PoStatus, Template
from app.models.settings import OrgSettings, UserSettings


async def get_user_settings(user_id: str) -> UserSettings:
    settings = await UserSettings.find_one(UserSettings.user_id == user_id)
    return settings or UserSettings(user_id=user_id)


async def update_user_settings(
    user_id: str, language: Optional[str] = None, timezone: Optional[str] = None
) -> UserSettings:
    settings = await UserSettings.find_one(UserSettings.user_id == user_id)
    if not settings:
        settings = UserSettings(user_id=user_id)
    if language is not None:
        settings.language = language
    if timezone is not None:
        settings.timezone = timezone
    await settings.save()
    return settings


async def get_org_settings(org_id: str) -> OrgSettings:
    settings = await OrgSettings.find_one(OrgSettings.org_id == org_id)
    return settings or OrgSettings(org_id=org_id)


# Sentinel so "clear the default policy" (send "") is distinguishable from
# "this field wasn't part of the PATCH" (omit it, defaults to UNSET) — a
# plain `None` default on the parameter can't carry both meanings.
UNSET = object()


async def update_org_settings(
    org_id: str,
    caller_email: str,
    default_policy_id=UNSET,
    approval_workflow: Optional[str] = None,
    retention_days: Optional[int] = None,
    require_decisions_on_critical: Optional[bool] = None,
) -> OrgSettings:
    if retention_days is not None and retention_days <= 0:
        raise ValidationError("retention_days must be greater than 0")

    if default_policy_id is not UNSET and default_policy_id:
        # "the caller can use" mirrors list_templates' "my library" filter
        # (app/api/policy.py) — the same scoping the policy selector itself
        # applies, so a default can't point at a policy the org couldn't
        # actually pick in the compliance-check flow.
        policy = await Template.get(default_policy_id)
        if not policy or policy.created_by != caller_email or policy.status != PoStatus.ACTIVE:
            raise ValidationError("default_policy_id must be an active policy you can use")

    settings = await OrgSettings.find_one(OrgSettings.org_id == org_id)
    if not settings:
        settings = OrgSettings(org_id=org_id)
    if default_policy_id is not UNSET:
        settings.default_policy_id = (default_policy_id or None) if isinstance(default_policy_id, str) else None
    if approval_workflow is not None:
        settings.approval_workflow = approval_workflow
    if retention_days is not None:
        settings.retention_days = retention_days
    if require_decisions_on_critical is not None:
        settings.require_decisions_on_critical = require_decisions_on_critical
    await settings.save()
    return settings

from pydantic import BaseModel, EmailStr, Field
from fastapi import APIRouter, Depends, HTTPException

from app.deps.deps import get_current_user
from app.models.organization import Role
from app.models.user import User
from app.services.organizations import (
    bulk_invite,
    cancel_invite,
    change_member_role,
    create_or_rename_org,
    get_or_create_personal_org,
    get_user_role_in_org,
    list_org_members_detailed,
    list_pending_invites,
    remove_member,
)
from app.services.activity import log_activity
from app.services.notifications import create_notification
from app.models.notification import NotificationType

router = APIRouter(prefix="/organizations", tags=["Organizations"])


class CreateOrgRequest(BaseModel):
    name: str = Field(min_length=1)


class BulkInviteRequest(BaseModel):
    emails: list[EmailStr]
    role: Role = Role.EDITOR


class ChangeRoleRequest(BaseModel):
    role: Role


def _org_response(org, role: Role) -> dict:
    return {"id": str(org.id), "name": org.name, "role": role.value}


async def _require_admin(user: User) -> str:
    """Resolves the caller's org and confirms they're its admin. Returns the
    org_id — shared by every member-management endpoint below since they
    all operate on "the caller's own org", not one derived from a path
    param the way contract endpoints do."""
    org = await get_or_create_personal_org(str(user.id), user.full_name)
    role = await get_user_role_in_org(str(user.id), str(org.id))
    if role != Role.ADMIN:
        raise HTTPException(status_code=403, detail="Requires admin role")
    return str(org.id)


@router.get("/me")
async def get_my_org(user: User = Depends(get_current_user)):
    """
    The current user's org, creating a personal one lazily if they somehow
    don't have one yet (e.g. hit the API directly before ever onboarding).
    """
    org = await get_or_create_personal_org(str(user.id), user.full_name)
    role = await get_user_role_in_org(str(user.id), str(org.id))
    return _org_response(org, role or Role.ADMIN)


@router.post("")
async def create_org(payload: CreateOrgRequest, user: User = Depends(get_current_user)):
    """The "create your organization" onboarding step."""
    org = await create_or_rename_org(str(user.id), payload.name)
    return _org_response(org, Role.ADMIN)


@router.post("/invites")
async def invite_team(payload: BulkInviteRequest, user: User = Depends(get_current_user)):
    """Bulk-invite by email — used by onboarding, and reusable from the
    Team settings page."""
    org = await get_or_create_personal_org(str(user.id), user.full_name)
    results = await bulk_invite(str(org.id), str(user.id), payload.emails, payload.role)
    await log_activity(
        org_id=str(org.id),
        actor_id=str(user.id),
        action_type="member.invited",
        target_type="organization",
        target_id=str(org.id),
        metadata={"emails": payload.emails, "role": payload.role.value},
    )

    # Only "added" results have a real account to notify immediately —
    # "invited" ones don't exist yet (see bulk_invite's docstring).
    for result in results:
        if result["status"] == "added":
            added_user = await User.find_one(User.email == result["email"])
            if added_user:
                await create_notification(
                    user_id=str(added_user.id),
                    type=NotificationType.MEMBER_INVITED,
                    body=f'You were added to "{org.name}" as {payload.role.value}',
                    link="/settings",
                )
    return {"org_id": str(org.id), "results": results}


@router.get("/invites")
async def get_pending_invites(user: User = Depends(get_current_user)):
    org = await get_or_create_personal_org(str(user.id), user.full_name)
    invites = await list_pending_invites(str(org.id))
    return [
        {"id": str(i.id), "email": i.email, "role": i.role.value, "invited_by": i.invited_by}
        for i in invites
    ]


@router.delete("/invites/{invite_id}")
async def delete_invite(invite_id: str, user: User = Depends(get_current_user)):
    org_id = await _require_admin(user)
    ok = await cancel_invite(org_id, invite_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Invite not found")
    return {"status": "ok"}


@router.get("/members")
async def get_members(user: User = Depends(get_current_user)):
    org = await get_or_create_personal_org(str(user.id), user.full_name)
    return await list_org_members_detailed(str(org.id))


@router.put("/members/{user_id}")
async def update_member_role(
    user_id: str, payload: ChangeRoleRequest, user: User = Depends(get_current_user)
):
    org_id = await _require_admin(user)
    try:
        membership = await change_member_role(org_id, user_id, payload.role)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not membership:
        raise HTTPException(status_code=404, detail="Member not found")

    await log_activity(
        org_id=org_id,
        actor_id=str(user.id),
        action_type="member.role_changed",
        target_type="user",
        target_id=user_id,
        metadata={"new_role": membership.role.value},
    )
    await create_notification(
        user_id=user_id,
        type=NotificationType.MEMBER_ROLE_CHANGED,
        body=f"Your role was changed to {membership.role.value}",
        link="/settings",
    )
    return {"user_id": membership.user_id, "role": membership.role.value}


@router.delete("/members/{user_id}")
async def delete_member(user_id: str, user: User = Depends(get_current_user)):
    org_id = await _require_admin(user)
    try:
        ok = await remove_member(org_id, user_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not ok:
        raise HTTPException(status_code=404, detail="Member not found")

    await log_activity(
        org_id=org_id,
        actor_id=str(user.id),
        action_type="member.removed",
        target_type="user",
        target_id=user_id,
        metadata={},
    )
    return {"status": "ok"}

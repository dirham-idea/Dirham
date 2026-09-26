from pydantic import BaseModel, EmailStr, Field
from fastapi import APIRouter, Depends

from app.deps.deps import get_current_user
from app.models.organization import Role
from app.models.user import User
from app.services.organizations import (
    bulk_invite,
    create_or_rename_org,
    get_or_create_personal_org,
    get_user_role_in_org,
    list_org_members,
)

router = APIRouter(prefix="/organizations", tags=["Organizations"])


class CreateOrgRequest(BaseModel):
    name: str = Field(min_length=1)


class BulkInviteRequest(BaseModel):
    emails: list[EmailStr]
    role: Role = Role.EDITOR


def _org_response(org, role: Role) -> dict:
    return {"id": str(org.id), "name": org.name, "role": role.value}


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
    """The "invite your team" onboarding step (also reusable later from a
    real Team settings page)."""
    org = await get_or_create_personal_org(str(user.id), user.full_name)
    results = await bulk_invite(str(org.id), str(user.id), payload.emails, payload.role)
    return {"org_id": str(org.id), "results": results}


@router.get("/members")
async def get_members(user: User = Depends(get_current_user)):
    org = await get_or_create_personal_org(str(user.id), user.full_name)
    members = await list_org_members(str(org.id))
    return [
        {"user_id": m.user_id, "role": m.role.value, "org_id": m.org_id}
        for m in members
    ]

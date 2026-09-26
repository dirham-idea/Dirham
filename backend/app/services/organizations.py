from typing import Optional

from beanie import PydanticObjectId

from app.models.organization import Membership, Organization, Role


async def get_or_create_personal_org(user_id: str, user_full_name: str) -> Organization:
    """
    Every user needs an org to own contracts under. Rather than requiring a
    migration script for accounts that existed before this model did, this
    lazily creates a personal org (with the user as its ADMIN) the first
    time one is needed — called from contract creation, so both brand-new
    and pre-existing accounts get one transparently.
    """
    membership = await Membership.find_one(Membership.user_id == user_id)
    if membership:
        org = await Organization.get(PydanticObjectId(membership.org_id))
        if org:
            return org
        # Membership pointed at a since-deleted org — fall through and
        # create a fresh one rather than leaving the user stuck.

    org = Organization(name=f"{user_full_name}'s Workspace", created_by=user_id)
    await org.insert()
    await Membership(user_id=user_id, org_id=str(org.id), role=Role.ADMIN).insert()
    return org


async def get_user_role_in_org(user_id: str, org_id: str) -> Optional[Role]:
    membership = await Membership.find_one(
        Membership.user_id == user_id, Membership.org_id == org_id
    )
    return membership.role if membership else None


async def list_org_members(org_id: str) -> list[Membership]:
    return await Membership.find(Membership.org_id == org_id).to_list()

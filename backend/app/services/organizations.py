from typing import Optional

from beanie import PydanticObjectId
from beanie.operators import In

from app.models.organization import Invite, InviteStatus, Membership, Organization, Role
from app.models.user import User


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


async def list_org_members_detailed(org_id: str) -> list[dict]:
    """Members joined with their user info — the raw Membership rows only
    carry user_id, which isn't useful for a UI to render on its own."""
    memberships = await list_org_members(org_id)
    if not memberships:
        return []

    users = await User.find(
        In(User.id, [PydanticObjectId(m.user_id) for m in memberships])
    ).to_list()
    users_by_id = {str(u.id): u for u in users}

    return [
        {
            "user_id": m.user_id,
            "role": m.role.value,
            "email": users_by_id[m.user_id].email if m.user_id in users_by_id else None,
            "full_name": users_by_id[m.user_id].full_name if m.user_id in users_by_id else None,
        }
        for m in memberships
    ]


async def list_pending_invites(org_id: str) -> list[Invite]:
    return await Invite.find(
        Invite.org_id == org_id, Invite.status == InviteStatus.PENDING
    ).to_list()


async def remove_member(org_id: str, user_id: str) -> bool:
    """Removes a member. Refuses to remove the org's last remaining admin —
    an org with zero admins can never manage itself again."""
    membership = await Membership.find_one(
        Membership.user_id == user_id, Membership.org_id == org_id
    )
    if not membership:
        return False

    if membership.role == Role.ADMIN:
        admin_count = await Membership.find(
            Membership.org_id == org_id, Membership.role == Role.ADMIN
        ).count()
        if admin_count <= 1:
            raise ValueError("Cannot remove the last admin of an organization")

    await membership.delete()
    return True


async def change_member_role(org_id: str, user_id: str, new_role: Role) -> Optional[Membership]:
    """Refuses to demote the org's last remaining admin, same reasoning as
    remove_member."""
    membership = await Membership.find_one(
        Membership.user_id == user_id, Membership.org_id == org_id
    )
    if not membership:
        return None

    if membership.role == Role.ADMIN and new_role != Role.ADMIN:
        admin_count = await Membership.find(
            Membership.org_id == org_id, Membership.role == Role.ADMIN
        ).count()
        if admin_count <= 1:
            raise ValueError("Cannot demote the last admin of an organization")

    membership.role = new_role
    await membership.save()
    return membership


async def cancel_invite(org_id: str, invite_id: str) -> bool:
    invite = await Invite.get(PydanticObjectId(invite_id))
    if not invite or invite.org_id != org_id or invite.status != InviteStatus.PENDING:
        return False
    await invite.delete()
    return True


async def create_or_rename_org(user_id: str, name: str) -> Organization:
    """
    The explicit "create your organization" onboarding step. A brand-new
    user (who hasn't auto-joined an org via an accepted invite — see
    auth.py's register()) has no membership yet, so this is a plain create
    in the common case. Re-running it (e.g. a page refresh mid-onboarding)
    renames the org they're already admin of instead of creating a
    duplicate.
    """
    membership = await Membership.find_one(Membership.user_id == user_id)
    if membership and membership.role == Role.ADMIN:
        org = await Organization.get(PydanticObjectId(membership.org_id))
        if org:
            org.name = name
            await org.save()
            return org

    org = Organization(name=name, created_by=user_id)
    await org.insert()
    await Membership(user_id=user_id, org_id=str(org.id), role=Role.ADMIN).insert()
    return org


async def bulk_invite(org_id: str, invited_by: str, emails: list[str], role: Role) -> list[dict]:
    """
    For each email: if that person already has an account, add them as a
    real Membership immediately (no invite/accept step needed — they can
    already log in). Otherwise create a pending Invite, converted into a
    Membership automatically the moment they register (see
    accept_pending_invites_for_email).
    """
    results = []
    for raw_email in emails:
        email = raw_email.strip().lower()
        if not email:
            continue

        existing_user = await User.find_one(User.email == email)
        if existing_user:
            already = await Membership.find_one(
                Membership.user_id == str(existing_user.id), Membership.org_id == org_id
            )
            if already:
                results.append({"email": email, "status": "already_member"})
                continue
            await Membership(user_id=str(existing_user.id), org_id=org_id, role=role).insert()
            results.append({"email": email, "status": "added"})
            continue

        already_invited = await Invite.find_one(
            Invite.email == email,
            Invite.org_id == org_id,
            Invite.status == InviteStatus.PENDING,
        )
        if already_invited:
            results.append({"email": email, "status": "already_invited"})
            continue

        await Invite(email=email, org_id=org_id, role=role, invited_by=invited_by).insert()
        results.append({"email": email, "status": "invited"})

    return results


async def accept_pending_invites_for_email(user_id: str, email: str) -> list[Membership]:
    """Called right after registration — converts any pending invites for
    this email into real memberships, so the new user lands directly in
    the org(s) they were invited to instead of getting a personal one."""
    invites = await Invite.find(
        Invite.email == email.lower(), Invite.status == InviteStatus.PENDING
    ).to_list()

    memberships = []
    for invite in invites:
        membership = Membership(user_id=user_id, org_id=invite.org_id, role=invite.role)
        await membership.insert()
        invite.status = InviteStatus.ACCEPTED
        await invite.save()
        memberships.append(membership)

    return memberships

"""Whose policies a user can see and check against: their own, their
teammates' (anyone sharing an organization with them) and the starter
library. Editing stays with the owner (the update/delete routes check
created_by)."""
from typing import List

from beanie import PydanticObjectId
from beanie.operators import In

from app.models.organization import Membership
from app.models.user import User

# Owner of the starter policies written by scripts/seed_policies.py.
SEED_CREATED_BY = "seed-script"


async def visible_policy_owners(user: User) -> List[str]:
    mine = await Membership.find(Membership.user_id == str(user.id)).to_list()
    org_ids = list({m.org_id for m in mine})
    user_ids = {str(user.id)}
    if org_ids:
        mates = await Membership.find(In(Membership.org_id, org_ids)).to_list()
        user_ids |= {m.user_id for m in mates}
    ids = [PydanticObjectId(u) for u in user_ids if PydanticObjectId.is_valid(u)]
    users = await User.find(In(User.id, ids)).to_list() if ids else []
    return sorted({user.email, SEED_CREATED_BY, *(u.email for u in users)})

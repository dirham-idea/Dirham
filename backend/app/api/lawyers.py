"""Lawyer directory (FR-LAW-19): GET /lawyers to find, /lawyers/me to list
yourself. Every route needs a logged-in user (mounted in main.py)."""
from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.deps.deps import get_current_user
from app.exceptions import NotFound
from app.models.lawyer import LawyerProfile, _now
from app.models.user import User
from app.services import lawyers
from app.services.law_domains import registry

router = APIRouter(prefix="/lawyers", tags=["lawyers"])


@router.get("")
async def list_lawyers(
    domain: Optional[str] = None,
    wilaya: Optional[str] = None,
    language: Optional[str] = None,
    q: Optional[str] = Query(None, max_length=80),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    return await lawyers.find_lawyers(domain, wilaya, language, q, limit, offset)


@router.get("/domains")
async def lawyer_domains():
    """The areas of law a lawyer can list, with their labels."""
    return {"domains": [{"slug": d.slug, "name": d.name, "name_fr": d.name_fr, "name_ar": d.name_ar} for d in registry().domains],
            "languages": list(lawyers.LANGUAGES)}


@router.get("/me")
async def my_profile(user: User = Depends(get_current_user)):
    p = await LawyerProfile.find_one(LawyerProfile.user_id == str(user.id))
    if not p:
        raise NotFound("You have no lawyer profile")
    return {**lawyers.public_view(p), "published": p.published}


@router.put("/me")
async def save_my_profile(body: lawyers.LawyerProfileIn, user: User = Depends(get_current_user)):
    p = await LawyerProfile.find_one(LawyerProfile.user_id == str(user.id))
    data = body.model_dump()
    if p:
        # bar_verified is an operator's decision: a lawyer editing their own
        # bar or number loses it until it is checked again.
        if p.bar_verified and (data["bar"] != p.bar or data["bar_number"] != p.bar_number):
            p.bar_verified = False
        for k, v in data.items():
            setattr(p, k, v)
        p.updated_at = _now()
        await p.save()
    else:
        p = LawyerProfile(user_id=str(user.id), **data)
        await p.insert()
    return {**lawyers.public_view(p), "published": p.published}


@router.delete("/me")
async def delete_my_profile(user: User = Depends(get_current_user)):
    p = await LawyerProfile.find_one(LawyerProfile.user_id == str(user.id))
    if not p:
        raise NotFound("You have no lawyer profile")
    await p.delete()
    return {"deleted": True}

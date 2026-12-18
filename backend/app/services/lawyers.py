"""Lawyer directory (FR-LAW-19): lawyers list themselves, people find them by
area of law and wilaya, and the law assistant suggests the ones listed for
the question's area. Only published profiles are ever shown, and only their
public fields (never the owning user id)."""
import re
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator

from app.models.lawyer import LawyerProfile
from app.services.law_domains import registry
from app.services.mcp_identity import McpIdentity

LANGUAGES = ("ar", "fr", "en", "ber")
SUGGEST_LIMIT = 3
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_URL = re.compile(r"^https?://[^\s]+$")


class LawyerProfileIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    bar: str = Field(min_length=2, max_length=120)
    bar_number: Optional[str] = Field(None, max_length=40)
    wilaya: str = Field(min_length=2, max_length=60)
    domains: List[str] = Field(min_length=1, max_length=10)
    languages: List[str] = Field(default_factory=list, max_length=4)
    bio: Optional[str] = Field(None, max_length=600)
    email: Optional[str] = Field(None, max_length=200)
    phone: Optional[str] = Field(None, max_length=40)
    website: Optional[str] = Field(None, max_length=200)
    published: bool = True

    @field_validator("domains")
    @classmethod
    def _known_domains(cls, v: List[str]) -> List[str]:
        unknown = [d for d in v if registry().get(d) is None]
        if unknown:
            raise ValueError(f"unknown law domains {unknown}; known: {registry().slugs}")
        return list(dict.fromkeys(v))

    @field_validator("languages")
    @classmethod
    def _known_languages(cls, v: List[str]) -> List[str]:
        bad = [x for x in v if x not in LANGUAGES]
        if bad:
            raise ValueError(f"unknown languages {bad}; known: {list(LANGUAGES)}")
        return list(dict.fromkeys(v))

    @field_validator("email")
    @classmethod
    def _email(cls, v: Optional[str]) -> Optional[str]:
        v = (v or "").strip() or None
        if v and not _EMAIL.match(v):
            raise ValueError("not an email address")
        return v

    @field_validator("website")
    @classmethod
    def _website(cls, v: Optional[str]) -> Optional[str]:
        v = (v or "").strip() or None
        if v and not _URL.match(v):
            raise ValueError("must start with http:// or https://")
        return v

    @field_validator("full_name", "bar", "wilaya", "bar_number", "bio", "phone")
    @classmethod
    def _strip(cls, v: Optional[str]) -> Optional[str]:
        return v.strip() if isinstance(v, str) else v


def public_view(p: LawyerProfile) -> Dict[str, Any]:
    return {
        "id": str(p.id),
        "full_name": p.full_name,
        "bar": p.bar,
        "bar_number": p.bar_number,
        "wilaya": p.wilaya,
        "domains": p.domains,
        "languages": p.languages,
        "bio": p.bio,
        "email": p.email,
        "phone": p.phone,
        "website": p.website,
        "bar_verified": p.bar_verified,
        "updated_at": p.updated_at.isoformat(),
    }


def _query(domain: Optional[str], wilaya: Optional[str], language: Optional[str]) -> Dict[str, Any]:
    q: Dict[str, Any] = {"published": True}
    if domain:
        q["domains"] = domain
    if wilaya:
        q["wilaya"] = {"$regex": f"^{re.escape(wilaya.strip())}$", "$options": "i"}
    if language:
        q["languages"] = language
    return q


async def find_lawyers(
    domain: Optional[str] = None,
    wilaya: Optional[str] = None,
    language: Optional[str] = None,
    q: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> Dict[str, Any]:
    query = _query(domain, wilaya, language)
    if q and q.strip():
        pattern = {"$regex": re.escape(q.strip()), "$options": "i"}
        query["$or"] = [{"full_name": pattern}, {"bar": pattern}, {"bio": pattern}]
    cursor = LawyerProfile.find(query)
    total = await cursor.count()
    found = await LawyerProfile.find(query).sort(
        [("bar_verified", -1), ("updated_at", -1)]
    ).skip(offset).limit(limit).to_list()
    return {"total": total, "lawyers": [public_view(p) for p in found]}


async def suggest_lawyers(identity: McpIdentity, domain: str, wilaya: Optional[str] = None) -> Dict[str, Any]:
    """The law assistant's tool: up to three published lawyers for an area of
    law, the ones in the user's wilaya first. Says plainly when none is listed."""
    if registry().get(domain) is None:
        return {"lawyers": [], "note": f"Unknown law domain {domain!r}; known: {', '.join(registry().slugs)}."}
    picked: List[LawyerProfile] = []
    if wilaya:
        picked = await LawyerProfile.find(_query(domain, wilaya, None)).sort(
            [("bar_verified", -1), ("updated_at", -1)]).limit(SUGGEST_LIMIT).to_list()
    if len(picked) < SUGGEST_LIMIT:
        seen = [p.id for p in picked]
        more = await LawyerProfile.find({**_query(domain, None, None), "_id": {"$nin": seen}}).sort(
            [("bar_verified", -1), ("updated_at", -1)]).limit(SUGGEST_LIMIT - len(picked)).to_list()
        picked += more
    result: Dict[str, Any] = {"domain": domain, "lawyers": [public_view(p) for p in picked]}
    if not picked:
        result["note"] = "No lawyer is listed in the Derham directory for this area of law yet."
    elif wilaya and not any(p.wilaya.lower() == wilaya.strip().lower() for p in picked):
        result["note"] = f"No lawyer is listed in {wilaya} for this area; these practise elsewhere."
    return result

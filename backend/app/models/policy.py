from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional
import uuid

from beanie import Document, PydanticObjectId
from pydantic import BaseModel, Field

class PoStatus(str, Enum):
    DRAFT = "draft"
    ACTIVE = "active"
    ARCHIVED = "archived"
    DELETED = "deleted"



class IndexStatus(str, Enum):
    INDEXED = "indexed"
    FAILED = "failed"


class Clause(BaseModel):
    clause_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    text: str
    numeric_limits: Optional[Dict[str, float]] = None
    mandatory: bool = True
    # FR-POL-07: for a clause drafted from an official page, the words of
    # that page it rests on (verified to be on it), the article and the page.
    source_excerpt: Optional[str] = None
    article_ref: Optional[str] = None
    source_url: Optional[str] = None
    retrieved_at: Optional[datetime] = None


class Template(Document):
    # template_id: Optional[str] = None
    name: str
    country: str
    policy_type: str
    description: Optional[str] = None
    version: int = 1
    clauses: List[Clause] = []
    created_by: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    status: PoStatus = PoStatus.DRAFT
    source_policy_id: Optional[str] = None
    # Provenance for policies drafted by web discovery (FR-POL-05), so a
    # reviewer can check the public source before activating the policy.
    source_url: Optional[str] = None
    source_title: Optional[str] = None
    # Whether the last save reached the policy index (FR-POL-02). None on
    # policies saved before this was recorded (#46).
    index_status: Optional[IndexStatus] = None
    index_error: Optional[str] = None

    class Settings:
        name = "templates"

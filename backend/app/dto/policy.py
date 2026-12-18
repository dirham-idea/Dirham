from datetime import datetime
from typing import List, Optional
from beanie import PydanticObjectId
from bson import ObjectId
from pydantic import BaseModel, Field
from app.models.policy import PoStatus

class ClauseSchema(BaseModel):
    clause_id: Optional[str] = Field(default_factory=lambda: str(ObjectId()))
    title: str
    text: str
    numeric_limits: Optional[dict] = None
    mandatory: bool = True
    source_excerpt: Optional[str] = None
    article_ref: Optional[str] = None
    source_url: Optional[str] = None
    retrieved_at: Optional[datetime] = None

class ClauseSchemaReponse(BaseModel):
    clause_id: Optional[str] = Field(default_factory=lambda: str(ObjectId()))
    title: str
    text: str
    numeric_limits: Optional[dict] = None
    mandatory: bool = True
    source_excerpt: Optional[str] = None
    article_ref: Optional[str] = None
    source_url: Optional[str] = None
    retrieved_at: Optional[datetime] = None
class TemplateCreateSchema(BaseModel):
    name: str
    country: str
    policy_type: str
    description: Optional[str] = None
    clauses: List[ClauseSchema] = []
    status: Optional[PoStatus] = PoStatus.DRAFT
    source_url: Optional[str] = None
    source_title: Optional[str] = None


class TemplateUpdateSchema(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    clauses: Optional[List[ClauseSchema]] = None
    status: Optional[PoStatus] = None
    updated_at: datetime = Field(default_factory=datetime.utcnow)

class TemplateReadSchema(BaseModel):
    id: Optional[PydanticObjectId]
    name: str
    country: str
    policy_type: str
    description: Optional[str]
    version: int
    clauses: List[ClauseSchema]
    created_by: str
    created_at: datetime
    updated_at: datetime
    status: PoStatus
    source_policy_id: Optional[str] = None
    source_url: Optional[str] = None
    source_title: Optional[str] = None
    index_status: Optional[str] = None
    index_error: Optional[str] = None


class TemplateImportSchema(BaseModel):
    source_policy_id: str
    custom_name: str


class TemplateFacetsSchema(BaseModel):
    countries: List[str]
    policy_types: List[str]


# Upper bound on one "Add policies" confirmation — each policy is embedded
# inline, so an unbounded list would make the request arbitrarily slow.
MAX_BULK_POLICIES = 20


class TemplateBulkCreateSchema(BaseModel):
    policies: List[TemplateCreateSchema] = Field(min_length=1, max_length=MAX_BULK_POLICIES)


class TemplateBulkCreateResponse(BaseModel):
    created: List[TemplateReadSchema]
    # Names the caller already owns in the same country — skipped rather
    # than duplicated when "Add policies" is confirmed twice.
    skipped: List[str]


class TemplateDiscoverSchema(BaseModel):
    country: str = Field(min_length=1, max_length=100)
    policy_type: str = Field(min_length=1, max_length=100)


class TemplateCatalogSchema(BaseModel):
    countries: List[str]
    policy_types: List[str]


  # Example of numeric_limits:
    # {
    #     "cap": 250000,            # maximum liability amount (QAR)
    #     "min_fee": 1000,          # minimum fee required
    #     "penalty_percent": 2.0    # late payment interest rate in %
    # }
    # Notes:
    # - All keys are optional depending on the clause type
    # - Used for validation, AI auto-correction, and enforcing policy rules


class ClauseResponse(BaseModel):
    clause_id: str
    template_id: str
    title: str
    text: str
    score: float
    country: str
    policy_type: str
    version: int
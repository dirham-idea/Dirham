from datetime import datetime
from enum import Enum
from typing import Optional
from beanie import Document, PydanticObjectId
from pydantic import BaseModel, Field


class ContractStatus(str, Enum):
    DRAFT = "draft"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    SIGNED = "signed"
    # Extraction or compliance-check crashed (bad OCR, empty content, agent
    # error, etc.) — this is the pipeline stopping on its own, not anyone
    # rejecting the contract. Kept separate from REJECTED (a real business
    # decision) so the UI can offer a retry instead of implying a verdict.
    PROCESSING_FAILED = "processing_failed"


class clause(BaseModel):
    clause_id: str
    text: str
    content: Optional[str] = None
    heading: Optional[str] = None
    level: int
    type: Optional[str] = None
    confidence: Optional[float] = None
    # Drafted from a template (#30): the mandatory elements this clause
    # provides and the articles it is built on ({article_id, law_id, number}).
    elements: Optional[list[str]] = None
    articles: Optional[list[dict]] = None


class Risk(BaseModel):
    clause: str
    risk: str
    reason: str


class StageStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    STALE = "stale"


class Signature(BaseModel):
    """FR-SIGN-01: captured once, at the moment a contract moves to
    `signed`. Never edited or replaced afterward — a re-sign is a new
    contract version, not a mutation of this record."""
    image_key: str  # MinIO object key (DocumentBucket, prefix "signatures")
    signer_id: str
    signer_name: str
    signed_at: datetime = Field(default_factory=datetime.utcnow)


class StageState(BaseModel):
    """Per-stage pipeline state (FR-PIPE-06) — kept separate from the
    contract's business `status`, which only a human moves between
    draft/under_review/approved/rejected/signed."""
    status: StageStatus = StageStatus.PENDING
    error: Optional[str] = None
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    policy_ids: Optional[list[str]] = None


class ContractDocument(Document):
    file_name: str
    file_id: str
    category: Optional[str] = None
    clauses: Optional[list[clause]] = None
    content: Optional[str] = None
    status: ContractStatus = ContractStatus.DRAFT
    created_at: datetime = Field(default_factory=datetime.utcnow)
    uploaded_at: datetime = Field(default_factory=datetime.utcnow)
    version: int = 1
    last_updated: datetime = Field(default_factory=datetime.utcnow)
    risks: Optional[list[dict]] = None
    compliance_score: Optional[float] = None
    # How the clauses were found ("numbering" or "anchors") and the share of
    # the document they hold (#45). None on contracts extracted before.
    extraction_method: Optional[str] = None
    extraction_coverage: Optional[float] = None
    # Which formula computed compliance_score (services/compliance_score.py).
    # None: an agent self-reported score from before #44, not comparable.
    compliance_score_version: Optional[int] = None
    policy_ids: Optional[list[str]] = None
    # FR-COMP-03/D-11: the compliance roll-up, persisted on the contract
    # (not only on the ProcessingJob) so it survives a reload.
    executive_summary: Optional[str] = None
    recommendation: Optional[str] = None
    required_actions: Optional[list[str]] = None
    failed_checks: Optional[list[str]] = None
    # Law part of the last check (FR-LAW-05..07): articles, citation check, rule findings.
    law_check: Optional[dict] = None
    # Policies selected for the last check, and policy citations it removed (#46).
    policy_check: Optional[dict] = None
    # Typed facts from the last check (FR-LAW-13, #4): {status: done|failed,
    # schemas, facts: {Schema: {field: Fact}}, counts, contract_version,
    # stale, extracted_at} or {status: failed, error}. `stale` turns true
    # when the content or a clause changes after it (FR-COMP-06).
    facts: Optional[dict] = None
    # FR-COMP-09 (#18): {status: done|failed, values: {governing_law,
    # parties, place_of_performance, forum} as verified facts, user_set:
    # [fields an editor set, never overwritten by extraction], stale,
    # extracted_at, error}. Read in the extraction job.
    jurisdictions: Optional[dict] = None
    # FR-FIELD-02 (#49): {status: done|failed, clauses: {clause_id: [{domain,
    # confidence, reason: base|reference|keyword|category|llm}]},
    # unrouted_clauses, low_confidence_clauses, model, duration_s, stale,
    # routed_at, error}. Written by the extraction job (law_coordinator).
    routing_plan: Optional[dict] = None
    # FR-FIELD-05 (#50): {slug: {status: done|failed|not_covered (stale on
    # edit), clause_ids, articles, skipped, findings, reasoning, checklist,
    # error, duration_s, stale, finished_at}}, one per law domain of the last
    # check. Law findings carry `law_domain`.
    law_domains: Optional[dict] = None
    # FR-FIELD-06 (#51): the aggregated law review: {domains: {slug: results
    # and coverage}, findings (merged, arbitrated), conflicts, coverage,
    # natures, summary, summary_error, stale, aggregated_at}. No averaged
    # legal score. Built by law_aggregator after citation checks.
    law_report: Optional[dict] = None
    # FR-PIPE-06: per-stage pipeline state, distinct from business `status`.
    extraction: StageState = Field(default_factory=StageState)
    compliance: StageState = Field(default_factory=StageState)
    # Optional (not required) so contracts created before the org/roles model
    # existed keep loading unchanged — see app/deps/roles.py, which treats a
    # missing org_id as "no permission model applies yet" rather than denying
    # access.
    org_id: Optional[str] = None
    created_by: Optional[str] = None
    # FR-SIGN-01: only set once, when the contract moves to `signed`.
    signature: Optional[Signature] = None
    # L2 portfolio: the project this contract belongs to, its place in the
    # project's tree (models/project.py ContractRole) and the other party.
    project_id: Optional[str] = None
    project_role: Optional[str] = None
    counterparty: Optional[str] = None
    # Written only by scripts/seed_demo.py, which deletes by it (--remove).
    demo_seed: bool = False
    # FR-DRAFT-02 (#30): "drafted" when built from a law template, with the
    # template id/version and the form values it was filled from. None: uploaded.
    source: Optional[str] = None
    template: Optional[dict] = None

    class Settings:
        name = "contracts"
        
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
        populate_by_name = True
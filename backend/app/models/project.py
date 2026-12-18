from datetime import datetime
from enum import Enum
from typing import Optional

from beanie import Document
from pydantic import BaseModel, Field


class ContractRole(str, Enum):
    """Where a contract sits in a project's tree (one public contract on
    top, the contracts it spawns underneath)."""
    PUBLIC = "public"
    SUBCONTRACT = "subcontract"
    CDD = "cdd"
    ORDER = "order"
    # Dirham Lawyer: a document pre-filled when a legal case was opened.
    CASE_DOCUMENT = "case_document"


class ObligationKind(str, Enum):
    PAYMENT = "payment"            # money owed to us, e.g. a situation de travaux
    GUARANTEE = "guarantee"        # a deposit or retention held by the client
    DEADLINE = "deadline"          # a date someone must act by
    PRICE_REVISION = "price_revision"
    AVENANT = "avenant"            # an amendment that grew the contract


class ObligationOrigin(str, Enum):
    """`seeded` rows come from the demo seed (scripts/seed_demo.py);
    `extracted` rows will come from L1 clause extraction. The dashboard
    reads both the same way, so extraction can replace the seed without a
    redesign."""
    SEEDED = "seeded"
    EXTRACTED = "extracted"


class Obligation(BaseModel):
    obligation_id: str
    kind: ObligationKind
    label: str
    due_date: Optional[datetime] = None
    amount: Optional[float] = None  # DZD
    settled: bool = False           # paid, released or done
    # Which contract and clause it comes from, so the UI can link back to L1.
    contract_id: Optional[str] = None
    clause_id: Optional[str] = None
    law_ref: Optional[str] = None   # shown as a footnote, never as the headline
    origin: ObligationOrigin = ObligationOrigin.EXTRACTED
    # Kind-specific numbers, e.g. {"index_change_pct": 18} on a price revision.
    meta: dict = Field(default_factory=dict)


class Project(Document):
    org_id: str
    reference: str
    name: str
    client: str
    contract_amount: float  # DZD, the public contract's initial amount
    # Avenants above this share of the initial amount need the marchés
    # commission's review (decree 15-247 art 136: 20% for works).
    avenant_review_threshold: float = 0.20
    # Annual rate for late-payment (moratory) interest on unpaid situations.
    late_interest_rate: float = 0.0
    # What one CDD requalified into a CDI is estimated to cost (DZD).
    cdd_requalification_cost: float = 0.0
    obligations: list[Obligation] = Field(default_factory=list)
    created_by: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    # Written only by scripts/seed_demo.py, which deletes by it (--remove).
    demo_seed: bool = False

    class Settings:
        name = "projects"

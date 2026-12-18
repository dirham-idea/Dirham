"""Typed contract facts (FR-LAW-13, #4).

Models are bad at "is 12 months more than the legal maximum?" over a long
contract and good at "what is the probation period in this clause?". So the
model only *reads* facts; code checks them (rules, #8). Every fact says
where it came from: `found` with the clause and a verbatim quote, `absent`,
or `unclear`. A `found` fact whose quote is not in its clause is downgraded
to `unclear` in code (services/fact_extractor.py).

The schema names match `facts_schema` in app/law_corpus/domains.yaml.
"""
from enum import Enum
from typing import Dict, Generic, List, Literal, Optional, Type, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class FactStatus(str, Enum):
    FOUND = "found"
    ABSENT = "absent"
    UNCLEAR = "unclear"


class Fact(BaseModel, Generic[T]):
    value: Optional[T] = None
    status: FactStatus = Field(description="found: stated in the contract; absent: not in it; unclear: ambiguous or contradictory")
    clause_id: Optional[str] = Field(default=None, description="The clause it is stated in (required when found)")
    source_quote: Optional[str] = Field(
        default=None, description="The exact words of that clause that state it, copied character for character (required when found)"
    )
    # Set by code when a fact is downgraded (e.g. its quote is not in the clause).
    note: Optional[str] = None


class Duration(BaseModel):
    amount: float
    unit: Literal["day", "week", "month", "year"]


class Money(BaseModel):
    amount: float
    currency: Optional[str] = Field(default=None, description="ISO code, e.g. DZD, EUR")


class Party(BaseModel):
    name: str
    type: Literal["natural", "legal"] = Field(description="natural person or legal entity")


class Penalty(BaseModel):
    amount: Optional[float] = None
    base: Optional[str] = Field(default=None, description="What the amount applies to, e.g. 'per day of delay', '% of the contract price'")
    clause_id: Optional[str] = None


class NonCompete(BaseModel):
    duration_months: Optional[float] = None
    territory: Optional[str] = None
    compensation: Optional[str] = None


class CommonFacts(BaseModel):
    governing_law: Fact[str]
    competent_court: Fact[str]
    contract_date: Fact[str] = Field(description="As written, or ISO date YYYY-MM-DD")
    parties: Fact[List[Party]]
    penalty_clauses: Fact[List[Penalty]]
    interest_rate: Fact[float] = Field(description="Percent per year")
    language_versions: Fact[List[str]] = Field(
        description="Only when the contract states the languages it is made in (e.g. 'fait en deux exemplaires, en arabe et en français'); never inferred from the language it is written in"
    )


class EmploymentFacts(BaseModel):
    contract_type: Fact[Literal["CDI", "CDD"]] = Field(description="Open-ended (CDI) or fixed-term (CDD)")
    cdd_duration: Fact[Duration]
    probation: Fact[Duration]
    trial_renewal: Fact[bool] = Field(description="Whether the probation period can be renewed")
    weekly_hours: Fact[float]
    paid_leave_days: Fact[float]
    notice_period: Fact[Duration]
    non_compete: Fact[NonCompete]
    salary: Fact[Money]


class CommercialFacts(BaseModel):
    payment_term_days: Fact[float]
    late_payment_penalty: Fact[str]
    limitation_of_liability: Fact[str]
    exclusivity: Fact[bool]
    termination_unilateral: Fact[bool] = Field(description="Whether one party may terminate on its own without a breach")
    jurisdiction_clause: Fact[str]


class DataFacts(BaseModel):
    processes_personal_data: Fact[bool]
    data_categories: Fact[List[str]]
    role: Fact[Literal["controller", "processor", "joint_controller"]]
    transfer_abroad: Fact[bool]
    transfer_destination: Fact[str]
    retention_period: Fact[Duration]
    security_measures: Fact[bool]


FACT_SCHEMAS: Dict[str, Type[BaseModel]] = {
    "CommonFacts": CommonFacts,
    "EmploymentFacts": EmploymentFacts,
    "CommercialFacts": CommercialFacts,
    "DataFacts": DataFacts,
}

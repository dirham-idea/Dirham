
import time
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field
from agno.agent import Agent
from app.config import settings
from app.services.llm import agent_model_kwargs, classify_llm_error, structured_content
from app.logger import logger


class ExtractedClause(BaseModel):
    """Single extracted clause"""
    clause_id: str = Field(description="Unique ID like '1', '1.1', '2.3.4'")
    text: str = Field(description="Full clause text")
    heading: Optional[str] = Field(default=None, description="Clause heading/title")
    level: int = Field(description="Hierarchy level: 0=root, 1=section, 2=subsection")


# Must match the fixed category list in the frontend's category picker
# (frontend/src/components/editor/metadata-form.tsx).
class ContractCategory(str, Enum):
    CREDIT_FACILITY = "Credit Facility"
    SECURITY = "Security"
    ISLAMIC_FINANCE = "Islamic Finance"
    REAL_ESTATE = "Real Estate"
    EMPLOYMENT = "Employment"
    COMMERCIAL = "Commercial"
    PROCUREMENT = "Procurement"


class ClauseExtractionResult(BaseModel):
    """Complete extraction result"""
    clauses: List[ExtractedClause]
    total_clauses: int
    category: ContractCategory = Field(
        description="Best-fit category for the whole contract"
    )


def extract_clauses(contract_text: str) -> ClauseExtractionResult:
    agent = Agent(
        name="ClauseExtractor",
        **agent_model_kwargs("primary", settings.LLM_REASONING_EXTRACTION),
        instructions=[
            "Given a legal contract Extract ALL its clauses with hierarchical structure, regardless of language (English or Arabic).",
            "Things such as titles, headers, footers, signatures, and other non-content elements should be ignored.",
            "Handle both Left-to-Right (LTR) and Right-to-Left (RTL) document structures.",
            "Identify clause IDs based on the following numbering formats:",
            "  - **Standard English/Western:** 1, 1.1, 2.3.4, (a), (i), A.",
            "  - **Arabic/Legal:** **Arabic Numerals (١, ٢, ٣)**, **Hindi-Arabic Numerals (1, 2, 3)**, and standard Roman numerals.",
            "Detect headings and titles for each clause.",
            "Determine hierarchical level (0=root, 1=main section, 2=subsection, etc.) based on the numbering depth.",
            "Maintain the original text exactly as written in the `text` field.",
            "If no explicit numbering exists, deduce and create a logical structural hierarchy and use sequential IDs.",
            "Don't skip any clauses or sections.",
            "Each clause in a contract is a standalone statement or a group of statements that are related to a single topic or a single action.",
            "Trim whitespaces or extra punctuation, focus on the main content of the clause.",
            "",
            "Also classify the contract as a whole into exactly one category:",
            "- Credit Facility: loans, credit lines, financing/facility agreements.",
            "- Security: pledges, guarantees, collateral, mortgages securing an obligation.",
            "- Islamic Finance: Sharia-compliant financing (Murabaha, Ijara, Sukuk, etc).",
            "- Real Estate: property sale, lease, or construction agreements.",
            "- Employment: employment, consulting, or labor agreements.",
            "- Commercial: general commercial/sales/service agreements not covered above.",
            "- Procurement: purchasing goods/services, vendor/supplier agreements.",
            "Pick the single best fit even if the contract doesn't cleanly match one category.",
        ],
        stream=False,
        output_schema=ClauseExtractionResult,
    )

    prompt = f"""

    {contract_text}
    """

    started = time.monotonic()
    try:
        response = agent.run(prompt)
    except Exception as e:
        logger.error(f"[ClauseExtractor] model={agent.model.id} failed after {time.monotonic() - started:.1f}s: {e}")
        raise classify_llm_error(e) from e
    logger.info(f"[ClauseExtractor] model={agent.model.id} completed in {time.monotonic() - started:.1f}s")
    return structured_content(response, ClauseExtractionResult, "ClauseExtractor")


class CategoryResult(BaseModel):
    category: ContractCategory = Field(
        description="Best-fit category for the whole contract"
    )


CATEGORY_INSTRUCTIONS = [
    "Classify this contract as a whole into exactly one category:",
    "- Credit Facility: loans, credit lines, financing/facility agreements.",
    "- Security: pledges, guarantees, collateral, mortgages securing an obligation.",
    "- Islamic Finance: Sharia-compliant financing (Murabaha, Ijara, Sukuk, etc).",
    "- Real Estate: property sale, lease, or construction agreements.",
    "- Employment: employment, consulting, or labor agreements.",
    "- Commercial: general commercial/sales/service agreements not covered above.",
    "- Procurement: purchasing goods/services, vendor/supplier agreements.",
    "Pick the single best fit even if the contract doesn't cleanly match one category.",
]


def classify_category(contract_text: str) -> ContractCategory:
    """
    Standalone classify-only call for contracts that already have clauses
    (e.g. a one-off backfill for older contracts) — reuses the fast
    suggestions model since this is a single simple classification, not
    worth paying for a full re-run of the heavier extraction agent.
    """
    agent = Agent(
        name="ContractCategorizer",
        **agent_model_kwargs("fast", settings.LLM_REASONING_CLASSIFIER),
        instructions=CATEGORY_INSTRUCTIONS,
        stream=False,
        output_schema=CategoryResult,
    )
    started = time.monotonic()
    try:
        response = agent.run(contract_text[:4000])
    except Exception as e:
        logger.error(f"[ContractCategorizer] model={agent.model.id} failed after {time.monotonic() - started:.1f}s: {e}")
        raise classify_llm_error(e) from e
    logger.info(f"[ContractCategorizer] model={agent.model.id} completed in {time.monotonic() - started:.1f}s")
    return structured_content(response, CategoryResult, "ContractCategorizer").category
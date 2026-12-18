
import time
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field
from agno.agent import Agent
from app.config import settings
from app.exceptions import ExtractionFailed, LLMInvalidOutput, LLMTimeout, LLMUnavailable
from app.services.clause_segmenter import (
    Anchor,
    Span,
    clause_text,
    coverage,
    preamble_share,
    segment_by_numbering,
    spans_from_anchors,
    with_preamble,
)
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


class ExtractionMethod(str, Enum):
    # The contract's own numbering, found by code (clause_segmenter).
    NUMBERING = "numbering"
    # Clause starts proposed by the LLM as opening words, placed by code.
    ANCHORS = "anchors"


class ClauseExtractionResult(BaseModel):
    """Complete extraction result. Clause texts are slices of the source."""
    clauses: List[ExtractedClause]
    total_clauses: int
    # None when the classifier was unreachable: the user picks one instead.
    category: Optional[ContractCategory] = None
    method: ExtractionMethod
    # Share of the document's text inside clauses (clause_segmenter.coverage).
    coverage: float


class ClauseAnchor(BaseModel):
    clause_id: str = Field(description="Unique ID like '1', '1.1', '2.3.4'")
    heading: Optional[str] = Field(default=None, description="Clause heading/title, if it has one")
    level: int = Field(description="Hierarchy level: 1=section, 2=subsection")
    anchor: str = Field(description="The clause's first 6 to 12 words, copied character for character")


class AnchorResult(BaseModel):
    clauses: List[ClauseAnchor]
    category: ContractCategory = Field(description="Best-fit category for the whole contract")


ANCHOR_INSTRUCTIONS = [
    "You split a legal contract (English, French or Arabic, left-to-right or right-to-left) into its clauses.",
    "Do NOT copy the clauses. For each clause, in document order, return only:",
    "- clause_id: its number if it has one, else sequential ('1', '2', ...);",
    "- heading: its title if it has one;",
    "- level: 1 for a main clause, 2 for a sub-clause;",
    "- anchor: the clause's FIRST 6 to 12 WORDS, copied exactly as written (same spelling, accents, punctuation).",
    "Each clause is a standalone statement or group of statements about one topic or one action.",
    "Cover the whole text: titles and signature blocks are not clauses, but no clause may be skipped.",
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
]


def windows(text: str, size: int) -> List[tuple]:
    """(offset, piece) windows of at most `size` characters, cut at a blank
    line (else a line end) when there is one, so no prompt is silently cut
    by the model's context (#45)."""
    out, start = [], 0
    while start < len(text):
        end = min(len(text), start + size)
        if end < len(text):
            cut = text.rfind("\n\n", start, end - 1)
            sep = 2
            if cut <= start:
                cut, sep = text.rfind("\n", start, end), 1
            if cut > start:
                end = cut + sep
        out.append((start, text[start:end]))
        start = end
    return out


def _anchor_spans(contract_text: str) -> tuple:
    """Clause spans from LLM-proposed anchors, window by window."""
    agent = Agent(
        name="ClauseAnchors",
        **agent_model_kwargs("primary", settings.LLM_REASONING_EXTRACTION),
        instructions=ANCHOR_INSTRUCTIONS,
        stream=False,
        output_schema=AnchorResult,
    )
    spans, category = [], None
    for offset, piece in windows(contract_text, settings.EXTRACTION_WINDOW_CHARS):
        if not piece.strip():
            continue
        started = time.monotonic()
        try:
            response = agent.run(piece)
        except Exception as e:
            logger.error(f"[ClauseAnchors] model={agent.model.id} failed after {time.monotonic() - started:.1f}s: {e}")
            raise classify_llm_error(e) from e
        logger.info(f"[ClauseAnchors] model={agent.model.id} completed in {time.monotonic() - started:.1f}s")
        result = structured_content(response, AnchorResult, "ClauseAnchors")
        category = category or result.category
        anchors = [Anchor(a.clause_id, a.heading, a.level, a.anchor) for a in result.clauses]
        found = spans_from_anchors(piece, anchors, offset=offset)
        if found and spans:
            # Text before this window's first anchor ends the previous
            # window's last clause.
            last = spans[-1]
            spans[-1] = Span(last.clause_id, last.heading, last.level, last.start, found[0].start)
        spans.extend(found)
    if spans:
        spans[-1].end = len(contract_text)
    if len({s.clause_id for s in spans}) < len(spans):
        # Each window restarts an unnumbered document at "1", and clause
        # edits and regeneration find a clause by its id: number them again.
        for i, span in enumerate(spans, start=1):
            span.clause_id = str(i)
    return with_preamble(contract_text, spans), category


def extract_clauses(contract_text: str, classify: bool = True) -> ClauseExtractionResult:
    """Clauses whose text is copied from the source by code, never re-typed
    by the model (#45).

    Numbered contracts are split on their own numbering, with one small
    classification call for the category. Others get LLM-proposed clause
    starts (anchors) that code must find in the text. Either way, a result
    covering less than EXTRACTION_MIN_COVERAGE of the document fails.
    `classify=False` skips the category call (the user already chose one).
    """
    spans = segment_by_numbering(contract_text)
    method = ExtractionMethod.NUMBERING
    category: Optional[ContractCategory] = None
    if spans and preamble_share(contract_text, spans) > 0.5:
        # Most of the document comes before the "numbering" found: likely a
        # short numbered list inside unnumbered clauses.
        logger.info("[extraction] numbering starts late in the document; asking for anchors")
        spans = []
    if spans:
        try:
            category = classify_category(contract_text) if classify else None
        except (LLMUnavailable, LLMTimeout, LLMInvalidOutput) as e:
            # The clauses don't depend on it: leave the category to the user.
            logger.warning("[extraction] category not classified: %s", e.message)
    else:
        method = ExtractionMethod.ANCHORS
        spans, category = _anchor_spans(contract_text)

    clauses = [
        ExtractedClause(clause_id=s.clause_id, heading=s.heading, level=s.level, text=clause_text(contract_text, s))
        for s in spans
    ]
    clauses = [c for c in clauses if c.text]
    covered = coverage(contract_text, spans)
    if clauses and covered < settings.EXTRACTION_MIN_COVERAGE:
        raise ExtractionFailed(
            f"Only {covered:.0%} of the document could be split into clauses "
            f"(at least {settings.EXTRACTION_MIN_COVERAGE:.0%} is required) — check the source file"
        )
    return ClauseExtractionResult(
        clauses=clauses, total_clauses=len(clauses), category=category, method=method, coverage=covered,
    )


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
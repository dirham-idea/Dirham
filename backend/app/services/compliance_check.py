import json
import time
from typing import Any, List, Optional, Dict
from beanie import PydanticObjectId
from pydantic import BaseModel, Field
from agno.agent import Agent
from app.config import settings
from app.exceptions import LLMUnavailable
from app.logger import logger
from app.services.embedding import TextDocumentProcessor
from app.services.llm import agent_model_kwargs, classify_llm_error, llm_call_timeout, llm_parallel_calls
from app.models.policy import Template
from duckduckgo_search import DDGS
from datetime import datetime
from enum import Enum
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
import asyncio

from app.services.law_citations import validate_citations
from app.services.policy_citation_verifier import PolicyEntry, entries_from_context, verify_policy_citations
from app.services.legal_reasoning import run_checklist, run_legal_reasoning
from app.services.compliance_score import SCORE_VERSION, count_severities, recommend, score_findings, summarize


# ============= ENUMS =============

class FindingType(str, Enum):
    """Type of compliance finding"""
    POLICY_VIOLATION = "policy_violation"
    MISSING_CLAUSE = "missing_clause"
    WEAK_PROVISION = "weak_provision"
    LEGAL_RISK = "legal_risk"
    FINANCIAL_RISK = "financial_risk"
    RED_FLAG = "red_flag"

class ComplianceDomain(str, Enum):
    """Domain/category of compliance"""
    POLICY_COMPLIANCE = "policy_compliance"
    FINANCIAL = "financial"
    LEGAL = "legal"
    DATA_PRIVACY = "data_privacy"
    PAYMENT_TERMS = "payment_terms"
    DISPUTE_RESOLUTION = "dispute_resolution"
    INDEMNIFICATION = "indemnification"
    CONFIDENTIALITY = "confidentiality"

class Severity(str, Enum):
    """Severity of the finding"""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"

class ImpactLevel(str, Enum):
    """Business impact if not addressed"""
    SEVERE = "severe"
    SIGNIFICANT = "significant"
    MODERATE = "moderate"
    MINIMAL = "minimal"

class AnalysisSource(str, Enum):
    """Which agent/system identified this finding"""
    COMPLIANCE_AGENT = "compliance_agent"
    TARIFF_AGENT = "tariff_agent"
    RULE_ENGINE = "rule_engine"  # deterministic numeric law limits (FR-LAW-07)
    LEGAL_REASONING_AGENT = "legal_reasoning_agent"  # per-clause verdicts over retrieved law (FR-LAW-14)
    LAW_CHECKLIST = "law_checklist"  # mandatory elements the law requires (FR-LAW-15)
    CROSS_DOMAIN_RULE = "cross_domain_rule"  # facts combined across law domains (FR-FIELD-07)
    EXTERNAL_REVIEW_AGENT = "external_review_agent"
    ORCHESTRATOR = "orchestrator"

# ============= MODELS =============

class PolicyReference(BaseModel):
    """Reference to specific company policy"""
    policy_name: str
    requirement: str
    section: Optional[str] = None
    # FR-COMP-08: the policy clause cited, as the prompt's [Policy: …] line
    # gives it; checked by services/policy_citation_verifier. The title is
    # set by code from the injected clause, never by the model.
    policy_clause_id: Optional[str] = None
    policy_clause_title: Optional[str] = None

class LawReference(BaseModel):
    """A law article a finding relies on (FR-LAW-05). article_id must come
    from the prompt's law block; #26 verifies it and the quote."""
    article_id: str
    quote: Optional[str] = None
    # The same passage from the article's official Arabic text, when the
    # finding gives one; kept only if it is in that text (FR-LAW-14).
    quote_ar: Optional[str] = None


class AffectedClause(BaseModel):
    """Clause(s) affected by this finding"""
    clause_id: str
    heading: Optional[str] = None
    excerpt: Optional[str] = Field(None, max_length=200)  # EXCERPT_MAX_CHARS

class RemediationAction(BaseModel):
    """Recommended action to address the finding"""
    action_type: str
    description: str
    priority: int = Field(1, ge=1, le=5)

class ComplianceFinding(BaseModel):
    """A single compliance finding"""
    finding_id: str
    finding_type: FindingType
    domain: ComplianceDomain
    severity: Severity
    impact: ImpactLevel
    confidence_score: float = Field(ge=0.0, le=1.0)
    title: str
    description: str
    affected_clauses: List[AffectedClause]
    policy_violations: List[PolicyReference] = Field(default_factory=list)
    law_references: List[LawReference] = Field(default_factory=list)
    remediation_actions: List[RemediationAction] = Field(default_factory=list)
    business_consequence: Optional[str] = None
    source: AnalysisSource
    # It cited law, and no citation survived the check (FR-LAW-06).
    uncited: bool = False
    # FR-COMP-08: False when a policy-scoped check's finding cites neither a
    # policy it was given nor law ("AI observation, not grounded in your
    # selected policies"). None when not checked (no policy selected).
    sourced: Optional[bool] = None
    # Legal reasoning / checklist (FR-LAW-14/15): void | reducible_by_judge |
    # missing_mandatory, and the clause rewritten to comply. The rewrite is
    # applied only through regenerate → diff → confirm (FR-AI-07).
    legal_verdict: Optional[str] = None
    proposed_text: Optional[str] = None
    # Arabic for every law finding (FR-LAW-14): title, explanation, and the
    # proposed wording when the clause is not in Arabic (for reading; the
    # rewrite keeps the clause's language).
    title_ar: Optional[str] = None
    description_ar: Optional[str] = None
    proposed_text_ar: Optional[str] = None
    # FR-FIELD-04: the law domain whose run produced it (law findings only).
    law_domain: Optional[str] = None
    law_domains: List[str] = Field(default_factory=list)  # every domain that raised it
    # FR-FIELD-07: the rule, the indicators that fired and the domain of each cited article.
    cross_domain: Optional[Dict[str, Any]] = None

class ComplianceMetrics(BaseModel):
    """Detailed metrics about the compliance check"""
    # Computed from the findings (services/compliance_score.py), never by an agent.
    overall_score: float = Field(ge=0.0, le=1.0)
    score_version: int = SCORE_VERSION
    completeness_score: float = Field(ge=0.0, le=1.0)
    total_findings: int
    critical_count: int
    high_count: int
    medium_count: int
    low_count: int
    domains_analyzed: List[ComplianceDomain]
    missing_critical_clauses: List[str] = Field(default_factory=list)

class ComplianceCheckResult(BaseModel):
    """Complete compliance check result"""
    findings: List[ComplianceFinding] = Field(default_factory=list)
    metrics: ComplianceMetrics
    contract_id: str
    analysis_timestamp: datetime = Field(default_factory=datetime.now)
    agents_used: List[AnalysisSource]
    failed_checks: List[str] = Field(default_factory=list)
    executive_summary: str
    recommendation: str
    required_actions: List[str] = Field(default_factory=list)
    # Law part of the check: articles given, citations checked/dropped,
    # uncited findings, numeric-rule findings (FR-LAW-05..07).
    law_check: Optional[Dict[str, Any]] = None
    # Policy part: how many policies were selected, and policy citations
    # removed because no policy was given to the agents (#46).
    policy_check: Optional[Dict[str, Any]] = None

class ClauseWithCompliance(BaseModel):
    clause_id: str
    text: str
    heading: Optional[str] = None
    level: int

# The agents never search a knowledge base: selected policies are retrieved
# per clause and put in the prompt (resolve_policy_context). The default
# "company_policies" collection they used to search when none was selected
# had nothing in it, so a no-policy check passed off the model's own opinion
# as policy findings (#46).
def create_compliance_agent() -> Agent:
    return Agent(
        name="ComplianceChecker",
        **agent_model_kwargs("primary", settings.LLM_REASONING_COMPLIANCE),
        instructions=[
            "You are a contract compliance expert checking against company policies.",
            "Review each clause against the company policies in the prompt's 'Company Policies' block, if there is one.",
            "Money terms (price, price revision, payment terms, late-payment penalties, fees, tariffs) belong to a separate financial reviewer: do not report them.",
            "If the prompt has no 'Company Policies' block, no policy was selected: leave policy_violations empty and never name a policy.",
            "For each issue found, create a detailed finding with:",
            "- finding_id: unique ID like 'COMP-001'",
            "- finding_type: one of: policy_violation, missing_clause, weak_provision, legal_risk, financial_risk, red_flag",
            "- domain: MUST be one of: policy_compliance, financial, legal, data_privacy, payment_terms, dispute_resolution, indemnification, confidentiality",
            "- severity: one of: critical, high, medium, low, info",
            "- impact: one of: severe, significant, moderate, minimal",
            "- confidence_score: number between 0.0-1.0",
            "- title: short descriptive title",
            "- description: detailed explanation",
            "- affected_clauses: list of objects with clause_id (STRING not number), heading (optional), excerpt (optional, max 200 chars)",
            "- policy_violations: list of violated policies with policy_name, policy_clause_id, requirement, section (optional)",
            "- law_references: list of {article_id, quote} for law articles the finding relies on (empty if none)",
            "- remediation_actions: list of actions with action_type, description, priority (INTEGER 1-5, NOT string)",
            "- business_consequence: what could happen if not fixed",
            "- source: 'compliance_agent'",
            "",
            "If the prompt includes a 'Company Policies' block, each entry is prefixed like '[Policy: <name> | ...]' —",
            "use that exact <name> as policy_name, and the id after it as policy_clause_id, in policy_violations so findings trace back to the right saved policy clause.",
            "Each entry also says which contract clause(s) it was found for: compare it with those clauses.",
            "If the prompt includes an 'Applicable law' block, each entry starts with '[Law article_id=<id> | ...]'.",
            "That block is LAW, not company policy: cite it only in law_references, with that exact article_id and a quote copied word for word from its text. Never cite an article that is not in the block.",
            "CRITICAL: clause_id MUST be a STRING (e.g., '1', '2.1'), priority MUST be an INTEGER 1-5",
            "Your output MUST be a JSON object: {'findings': [...]} (an empty list when nothing is wrong). Do not score the contract."
        ],
        search_knowledge=False,
        stream=False,
    )


def create_tariff_agent() -> Agent:
    return Agent(
        name="TariffManagementAgent",
        **agent_model_kwargs("primary", settings.LLM_REASONING_COMPLIANCE),
        instructions=[
            "You are a Tariff and Financial Risk expert checking against company policies.",
            "Review only the money terms: price, price revision, payment terms, late-payment penalties, fees, tariff classification and cost exposure.",
            "Do not report data protection, liability, termination, duration, subcontracting, governing law or other non-financial issues: another reviewer covers them.",
            "For each issue found, create a detailed finding with:",
            "- finding_id: unique ID like 'TAR-001'",
            "- finding_type: one of: policy_violation, missing_clause, weak_provision, legal_risk, financial_risk, red_flag",
            "- domain: MUST be one of: policy_compliance, financial, legal, data_privacy, payment_terms, dispute_resolution, indemnification, confidentiality",
            "- severity: one of: critical, high, medium, low, info",
            "- impact: one of: severe, significant, moderate, minimal",
            "- confidence_score: number between 0.0-1.0",
            "- title: short descriptive title",
            "- description: detailed explanation",
            "- affected_clauses: list of objects with clause_id (STRING not number), heading (optional), excerpt (optional, max 200 chars)",
            "- policy_violations: list of violated policies with policy_name, policy_clause_id, requirement, section (optional)",
            "- law_references: list of {article_id, quote} for law articles the finding relies on (empty if none)",
            "- remediation_actions: list of actions with action_type, description, priority (INTEGER 1-5, NOT string)",
            "- business_consequence: financial impact if not fixed",
            "- source: 'tariff_agent'",
            "",
            "If the prompt includes a 'Company Policies' block, each entry is prefixed like '[Policy: <name> | ...]' —",
            "use that exact <name> as policy_name, and the id after it as policy_clause_id, in policy_violations so findings trace back to the right saved policy clause.",
            "Each entry also says which contract clause(s) it was found for: compare it with those clauses.",
            "If the prompt includes an 'Applicable law' block, each entry starts with '[Law article_id=<id> | ...]'.",
            "That block is LAW, not company policy: cite it only in law_references, with that exact article_id and a quote copied word for word from its text. Never cite an article that is not in the block.",
            "CRITICAL: clause_id MUST be a STRING (e.g., '1', '2.1'), priority MUST be an INTEGER 1-5",
            "If the prompt has no 'Company Policies' block, no policy was selected: leave policy_violations empty and never name a policy.",
            "Your output MUST be a JSON object: {'findings': [...]} (an empty list when nothing is wrong). Do not score the contract."
        ],
        search_knowledge=False,
        stream=False,
    )


def create_risk_review_agent() -> Agent:
    return Agent(
        name="ExternalRiskReviewAgent",
        **agent_model_kwargs("primary", settings.LLM_REASONING_COMPLIANCE),
        instructions=[
            "You are an independent risk auditor identifying risks and missing provisions BEYOND company policies.",
            "Focus on market standards, legal gaps, missing clauses, and commercially unfavorable terms.",
            "Use the 'check_external_web_data' tool to verify external data and industry standards.",
            "For each issue found, create a detailed finding with:",
            "- finding_id: unique ID like 'EXT-001'",
            "- finding_type: one of: policy_violation, missing_clause, weak_provision, legal_risk, financial_risk, red_flag",
            "- domain: MUST be one of: policy_compliance, financial, legal, data_privacy, payment_terms, dispute_resolution, indemnification, confidentiality",
            "- severity: one of: critical, high, medium, low, info",
            "- impact: one of: severe, significant, moderate, minimal",
            "- confidence_score: number between 0.0-1.0",
            "- title: short descriptive title",
            "- description: detailed explanation",
            "- affected_clauses: list of objects with clause_id (STRING not number), heading (optional), excerpt (optional, max 200 chars)",
            "- policy_violations: list (can be empty for external findings)",
            "- remediation_actions: list of actions with action_type, description, priority (INTEGER 1-5, NOT string)",
            "- business_consequence: what could happen if not fixed",
            "- source: 'external_review_agent'",
            "",
            "CRITICAL: clause_id MUST be a STRING (e.g., '1', '2.1' or 'Missing Provision'), priority MUST be an INTEGER 1-5",
            "Your output MUST be a JSON object: {'findings': [...]} (an empty list when nothing is wrong). Do not score the contract."
        ],
        
        tools=[check_external_web_data], 
        stream=False,
    )

def check_external_web_data(query: str) -> str:
    """Uses DuckDuckGo search to provide external context to the agent."""
    try:
        results = DDGS().text(keywords=query, max_results=5)
        
        formatted_results = "\n---\n".join([
            f"Title: {r['title']}\nSnippet: {r['snippet']}\nURL: {r['href']}"
            for r in results
        ])
        
        return f"External search results for '{query}':\n{formatted_results}"
    except Exception as e:
        return f"External search failed: {str(e)}. No external data found for '{query}'."


EXCERPT_MAX_CHARS = 200


def _shorten(text: str, limit: int) -> str:
    """text cut to at most limit chars, at a word boundary, ending in an ellipsis."""
    cut = text[: limit - 1]
    if " " in cut[limit // 2:]:
        cut = cut[: cut.rindex(" ")]
    return cut.rstrip(" ,;:.") + "…"


def _sanitize_finding_data(finding_data: Dict) -> Dict:
    """Sanitize finding data to match schema requirements"""
    sanitized = finding_data.copy()
    
    # Map invalid domains to valid ones
    domain_mapping = {
        'tariff_classification': 'financial',
        'regulatory': 'legal',
        'intellectual_property': 'legal',
        'commercial': 'financial',
    }
    
    if 'domain' in sanitized and sanitized['domain'] in domain_mapping:
        sanitized['domain'] = domain_mapping[sanitized['domain']]
    
    # Ensure affected_clauses have string clause_id
    if 'affected_clauses' in sanitized:
        for clause in sanitized['affected_clauses']:
            if 'clause_id' in clause and not isinstance(clause['clause_id'], str):
                clause['clause_id'] = str(clause['clause_id'])
            # The excerpt is a preview of the clause, capped at 200 chars;
            # models often quote the whole clause, and the cap used to fail
            # validation and drop the finding itself. Shorten the preview.
            excerpt = clause.get('excerpt')
            if isinstance(excerpt, str) and len(excerpt) > EXCERPT_MAX_CHARS:
                clause['excerpt'] = _shorten(excerpt, EXCERPT_MAX_CHARS)
    
    # Convert priority strings to integers
    if 'remediation_actions' in sanitized:
        priority_mapping = {
            'critical': 5,
            'high': 4,
            'medium': 3,
            'low': 2,
            'minimal': 1,
        }
        for action in sanitized['remediation_actions']:
            if 'priority' in action:
                if isinstance(action['priority'], str):
                    action['priority'] = priority_mapping.get(action['priority'].lower(), 3)
                elif not isinstance(action['priority'], int):
                    action['priority'] = 3
    
    return sanitized


def _parse_agent_json(raw_output: str) -> Dict:
    """Parse a specialist agent's JSON answer out of its raw text.

    After a knowledge-search tool call, agno joins the text of every
    assistant turn into `response.content`, so hosted models that narrate
    before calling the tool ("Je vérifie cette clause…") hand back prose
    followed by the JSON object. Decode from the first '{' instead of
    requiring the whole string to be JSON; anything unparseable still raises.
    """
    text = raw_output.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0].strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        if start == -1:
            raise
        data, _ = json.JSONDecoder().raw_decode(text[start:])
        return data


def _run_specialist_agent(
    agent: Agent,
    clauses: List[ClauseWithCompliance],
    contract_id: str,
    source: AnalysisSource,
    policy_context: Optional[str] = None,
    law_context: Optional[str] = None,
) -> Dict:
    """Run a specialist agent and return partial findings"""
    clauses_text = "\n\n".join([
        f"Clause {c.clause_id} - {c.heading or 'Untitled'}:\n{c.text}"
        for c in clauses
    ])
    policy_block = ""
    if policy_context:
        policy_block = f"""
Company Policies (the selected policies; the source of truth for policy findings):
{policy_context}
"""
    law_block = ""
    if law_context:
        law_block = f"""
Applicable law ({settings.LAW_JURISDICTION}; official text, cite by article_id in law_references):
{law_context}
"""
    prompt = f"""
Check these contract clauses for compliance/risks.

Contract ID: {contract_id}
Total Clauses: {len(clauses)}
{policy_block}{law_block}
Contract Clauses:
{clauses_text}

Return JSON strictly in the format defined by your instructions.
"""
    started = time.monotonic()
    try:
        response = agent.run(prompt, contract_id=contract_id)
        raw_output = (response.content or "").strip()

        if not raw_output or "unable to check" in raw_output.lower():
            # The model explicitly declined to answer — that's not the same
            # as "fully compliant" (NFR-01): no analysis actually happened.
            logger.warning(f"[{agent.name}] model={agent.model.id} returned no usable output for contract {contract_id}")
            return {"findings": [], "error": "Agent returned no usable output"}

        data = _parse_agent_json(raw_output)
        if not isinstance(data, dict) or not isinstance(data.get("findings"), list):
            # "Ran and found nothing" is an empty list; anything else means
            # we can't tell what the agent checked (NFR-01).
            logger.warning(f"[{agent.name}] model={agent.model.id} returned no findings list for contract {contract_id}")
            return {"findings": [], "error": "Agent output has no findings list"}
        logger.info(f"[{agent.name}] model={agent.model.id} completed in {time.monotonic() - started:.1f}s for contract {contract_id}")
        return data

    except Exception as e:
        logger.error(f"[{agent.name}] model={agent.model.id} failed after {time.monotonic() - started:.1f}s for contract {contract_id}: {e}")
        # NFR-01: a broken/timed-out agent must never look like a passing or
        # empty-but-clean check. The error lets check_compliance() tell "ran
        # and found nothing" apart from "didn't run".
        return {"findings": [], "error": str(e)}


def check_compliance_risks(
    clauses: List[ClauseWithCompliance], contract_id: str, policy_context: Optional[str] = None,
    law_context: Optional[str] = None,
) -> Dict:
    logger.info(f"Checking compliance risks for contract {contract_id}, clauses: {len(clauses)}")
    risk_agent = create_compliance_agent()
    return _run_specialist_agent(risk_agent, clauses, contract_id, AnalysisSource.COMPLIANCE_AGENT, policy_context, law_context)


def check_tariff_risks(
    clauses: List[ClauseWithCompliance], contract_id: str, policy_context: Optional[str] = None,
    law_context: Optional[str] = None,
) -> Dict:
    logger.info(f"Checking tariff risks for contract {contract_id}, clauses: {len(clauses)}")
    tariff_agent = create_tariff_agent()
    return _run_specialist_agent(tariff_agent, clauses, contract_id, AnalysisSource.TARIFF_AGENT, policy_context, law_context)


def check_external_context_risks(clauses: List[ClauseWithCompliance], contract_id: str) -> Dict:
    logger.info(f"Checking external context risks for contract {contract_id}, clauses: {len(clauses)}")
    risk_review_agent = create_risk_review_agent()
    return _run_specialist_agent(risk_review_agent, clauses, contract_id, AnalysisSource.EXTERNAL_REVIEW_AGENT)


def merge_policy_hits(per_clause: List[Any], max_clauses: int) -> List[Any]:
    """Policy clauses found for several contract clauses, merged.

    `per_clause` is [(contract clause_id, [ClauseResponse, ...]), ...].
    Returns [(ClauseResponse, [contract clause ids it was found for])], one
    entry per policy clause (best score kept), best first, at most
    `max_clauses`.
    """
    best: Dict[tuple, Any] = {}
    served: Dict[tuple, List[str]] = {}
    for contract_clause_id, hits in per_clause:
        for hit in hits:
            key = (hit.template_id, hit.clause_id)
            if key not in best or hit.score > best[key].score:
                best[key] = hit
            ids = served.setdefault(key, [])
            if contract_clause_id not in ids:
                ids.append(contract_clause_id)
    ranked = sorted(best, key=lambda k: best[k].score, reverse=True)[:max_clauses]
    return [(best[k], served[k]) for k in ranked]


class PolicyContext(str):
    """The policy block as the prompt text, carrying the policy clauses it
    holds (`entries`) for the citation verifier (FR-COMP-08). A str, so every
    caller that only needs the text keeps working."""

    entries: List[PolicyEntry]
    # Empty, yet the selected policies are indexed: the search ran and none
    # of their clauses is about this contract (a labor policy on a lease).
    no_match: bool

    def __new__(cls, text: str, entries: List[PolicyEntry], no_match: bool = False):
        obj = super().__new__(cls, text)
        obj.entries = entries
        obj.no_match = no_match
        return obj


def format_policy_context(merged: List[Any], name_by_id: Dict[str, str]) -> PolicyContext:
    """One line per policy clause, with its id and the contract clauses it
    is for."""
    lines, entries = [], []
    for clause, served in merged:
        name = name_by_id.get(clause.template_id, "Unknown Policy")
        lines.append(
            f"[Policy: {name} | {clause.clause_id} | {clause.policy_type} - {clause.country}"
            f" | for contract clause(s) {', '.join(served)}] {clause.title}: {clause.text}"
        )
        entries.append(PolicyEntry(name=name, clause_id=str(clause.clause_id), title=clause.title))
    return PolicyContext("\n".join(lines), entries)


async def resolve_policy_context(
    policy_ids: List[str], clauses: List[ClauseWithCompliance], top_k: Optional[int] = None
) -> str:
    """
    Fetch the selected policies' clauses relevant to each contract clause
    (Qdrant, filtered by template_id) and format them as agent context.

    One search per clause (#46): a single search over the first 4,000
    characters of the contract never reached the clauses further down, and
    one vector for many topics matched none of them well.

    Must run on the caller's event loop (the worker job awaits it before
    handing check_compliance to a thread). It used to run via asyncio.run()
    inside that thread — a second event loop — and the shared AsyncMongoClient
    / AsyncQdrantClient, bound to the worker's loop, failed there ("Cannot use
    AsyncMongoClient in different event loop", or an empty result), so every
    policy-scoped compliance check failed.
    """
    per_clause_k = top_k or settings.POLICY_TOP_K_PER_CLAUSE
    limit = asyncio.Semaphore(4)

    async def search(clause: ClauseWithCompliance):
        query = f"{clause.heading}\n{clause.text}" if clause.heading else clause.text
        async with limit:
            found = await TextDocumentProcessor.retrieve_clauses_by_template_ids(policy_ids, query, top_k=per_clause_k)
        return str(clause.clause_id), (found.data or []) if found.success else []

    per_clause = await asyncio.gather(*(search(c) for c in clauses if (c.text or "").strip()))
    merged = merge_policy_hits(per_clause, settings.POLICY_CONTEXT_MAX_CLAUSES)
    if not merged:
        # The search raises when the embedder or Qdrant is down, so empty
        # means nothing scored above RETRIEVAL_MIN_SCORE. With clauses indexed
        # that is an answer (no selected policy applies); with none, the
        # policies were never indexed and the check cannot run.
        indexed = await TextDocumentProcessor.count_clauses_by_template_ids(policy_ids)
        return PolicyContext("", [], no_match=indexed > 0)

    # Resolve template_id -> the user-facing policy name (their saved/custom name),
    # so findings can cite the actual library entry instead of a generic label.
    # policy_ids is already validated (format + ownership) by the caller
    # (compliance_check_endpoint) before a job is even created, but this
    # filters defensively rather than assuming that always holds.
    valid_ids = [tid for tid in policy_ids if PydanticObjectId.is_valid(tid)]
    templates = await Template.find({"_id": {"$in": [PydanticObjectId(tid) for tid in valid_ids]}}).to_list()
    return format_policy_context(merged, {str(t.id): t.name for t in templates})


def check_compliance(
    clauses: List[ClauseWithCompliance],
    contract_id: str,
    policy_ids: Optional[List[str]] = None,
    policy_context: Optional[str] = None,
    law_context: Optional[str] = None,
    law_skipped: Optional[str] = None,
    law_failed: bool = False,
    law: Optional[Any] = None,
    rule_findings: Optional[List[Dict[str, Any]]] = None,
    domain_legal: Optional[Dict[str, Any]] = None,
    law_domains: Optional[Dict[str, Any]] = None,
) -> ComplianceCheckResult:
    """
    Main compliance checking function that orchestrates multiple specialist agents,
    at once where the LLM server batches requests (llm_parallel_calls).

    When policy_ids is provided, the selected policy templates' clauses (embedded in Qdrant,
    filtered by template_id) are fetched and injected directly into the agent prompts, scoping
    the check to that specific policy set. With none selected, no policy is
    checked: findings citing one are not kept as policy findings (#46).
    """
    agents_used = []
    failed_checks = []
    all_findings = []

    # policy_context is resolved by the caller on its own event loop (see
    # resolve_policy_context) — never fetched from this worker thread.
    no_policy_match = bool(policy_ids) and not policy_context and getattr(policy_context, "no_match", False)
    if policy_ids and not policy_context and not no_policy_match:
        # The user explicitly scoped this check to specific policies, but
        # retrieval came back with nothing (either those policies have no
        # indexed clauses, or Qdrant/the embedding lookup failed). Silently
        # falling through would run the agents with
        # no policy context injected — i.e. checking against nothing while
        # claiming to check against the selected policies (D-1).
        raise LLMUnavailable(
            f"No relevant policy clauses found for the {len(policy_ids)} selected polic{'y' if len(policy_ids) == 1 else 'ies'} "
            "(none indexed, or none scored above RETRIEVAL_MIN_SCORE) — cannot run a policy-scoped compliance check."
        )

    # External review agent (live DuckDuckGo web search) is temporarily
    # disabled — it's the slowest and least reliable of the three (network
    # search + LLM reasoning stacked on top of each other), and heat/latency
    # from it was the more pressing problem to eliminate. Re-enable by adding
    # its future back in below once that agent gets its own attention.
    #
    # The compliance and tariff agents and the two legal agents (FR-LAW-14/15)
    # are independent, so they run at once wherever the server batches
    # requests (Brev's vLLM, hosted APIs): a check takes about as long as its
    # slowest agent instead of the sum of all four. On a local Ollama
    # llm_parallel_calls() is 1: running them together there was observed
    # overheating the machine and pushing agents past their timeout, so they
    # still go one at a time. Results are read in a fixed order, so the
    # outcome never depends on which call finished first.
    workers = llm_parallel_calls()
    legal_runs = []
    # FR-FIELD-04 (#50): the legal review already ran per law domain
    # (domain_analysis); its findings and reports come in ready.
    if law is not None and not law_skipped and domain_legal is None:
        legal_runs = [
            (run_legal_reasoning, AnalysisSource.LEGAL_REASONING_AGENT, "reasoning"),
            (run_checklist, AnalysisSource.LAW_CHECKLIST, "checklist"),
        ]
    with ThreadPoolExecutor(max_workers=workers) as executor:
        compliance_future = executor.submit(check_compliance_risks, clauses, contract_id, policy_context, law_context)
        tariff_future = executor.submit(check_tariff_risks, clauses, contract_id, policy_context, law_context)
        legal_futures = [(executor.submit(run, clauses, law), source, key) for run, source, key in legal_runs]

        # Sized from the active provider's per-call ceiling (Brev thinking
        # calls get BREV_LLM_TIMEOUT) plus headroom. An agent queued behind
        # others (fewer workers than agents) must also cover their turns, or
        # a flat timeout expires it while it is still waiting.
        agent_timeout = llm_call_timeout() + 30
        for index, (future, source, name) in enumerate([
            (compliance_future, AnalysisSource.COMPLIANCE_AGENT, "Compliance"),
            (tariff_future, AnalysisSource.TARIFF_AGENT, "Tariff"),
        ]):
            waves = index // workers + 1
            try:
                result = future.result(timeout=agent_timeout * waves)
                if result.get("error") or not isinstance(result.get("findings"), list):
                    # The agent ran but failed internally (see
                    # _run_specialist_agent): it's a failed check, and its
                    # turf is not counted as clean (NFR-01).
                    logger.error(f"{name} agent failed: {result.get('error')}")
                    failed_checks.append(f"{name}: {result.get('error') or 'no result'}")
                    continue
                if result.get("findings"):
                    # The LLM is instructed to include a "source" field on
                    # each finding, but small models frequently omit it —
                    # which used to fail ComplianceFinding validation
                    # (source is required) and silently drop otherwise-valid
                    # findings. We already know which agent produced these,
                    # so set it here rather than trusting the model's output.
                    for finding_data in result["findings"]:
                        finding_data.setdefault("source", source.value)
                    all_findings.extend(result["findings"])
                agents_used.append(source)
            except FutureTimeoutError:
                logger.error(f"{name} agent timed out after {agent_timeout * waves} seconds")
                failed_checks.append(f"{name}: timed out after {agent_timeout * waves} seconds")
            except Exception as e:
                logger.error(f"{name} agent error: {e}")
                failed_checks.append(f"{name}: {e}")

        # Legal reasoning per clause and the mandatory-elements checklist, over
        # the law given to the check only. They need law: none when it was
        # skipped, and a failure is a failed check (FR-COMP-05). Each bounds
        # its own calls (llm_call_timeout per batch), so no outer timeout.
        legal_objects: List[ComplianceFinding] = []
        reasoning_report: Dict[str, Any] = {"status": "skipped", "reason": law_skipped or "no law article was retrieved"}
        checklist_report: Dict[str, Any] = {"status": "skipped", "reason": law_skipped or "no law article was retrieved"}
        for future, source, key in legal_futures:
            try:
                found, report, failed = future.result()
            except Exception as e:  # a bug, not a model failure: still a failed check, never "ok"
                logger.error(f"{source.value} crashed: {type(e).__name__}: {e}")
                found, report, failed = [], {"status": "failed", "error": type(e).__name__}, [f"{source.value}: {type(e).__name__}"]
            failed_checks += failed
            if report["status"] in ("done", "partial"):
                agents_used.append(source)
            for data in found:
                try:
                    legal_objects.append(ComplianceFinding(**data))
                except Exception as e:
                    failed_checks.append(f"{source.value}: invalid finding ({type(e).__name__})")
            if key == "reasoning":
                reasoning_report = report
            else:
                checklist_report = report

        if domain_legal is not None:
            failed_checks += domain_legal["failed_checks"]
            reasoning_report, checklist_report = domain_legal["reasoning"], domain_legal["checklist"]
            for source, report in ((AnalysisSource.LEGAL_REASONING_AGENT, reasoning_report),
                                   (AnalysisSource.LAW_CHECKLIST, checklist_report)):
                if report.get("status") in ("done", "partial"):
                    agents_used.append(source)
            for data in domain_legal["findings"]:
                try:
                    legal_objects.append(ComplianceFinding(**data))
                except Exception as e:
                    failed_checks.append(f"{data.get('source', 'legal review')}: invalid finding ({type(e).__name__})")

    if not agents_used:
        # Every agent timed out or errored — no analysis actually happened.
        # Scoring zero findings would say 1.0 ("fully compliant") without a
        # single clause ever being checked. Failing loudly here means the job (and
        # contract) is marked failed instead of falsely approved — the
        # caller can retry rather than trust a score that was never actually
        # computed (NFR-01, FR-AI-04).
        raise LLMUnavailable(
            "All compliance analysis agents timed out or failed — no results available."
        )

    # Convert raw findings to ComplianceFinding objects
    findings_objects = []
    for finding_data in all_findings:
        try:
            # Sanitize data types before creating ComplianceFinding
            sanitized = _sanitize_finding_data(finding_data)
            finding = ComplianceFinding(**sanitized)
            findings_objects.append(finding)
        except Exception as e:
            logger.error(f"Error parsing finding for contract {contract_id}: {e}\nFinding data: {json.dumps(finding_data, indent=2, default=str)}")
    
    # #46: with no policy selected the agents were given no policy, so any
    # policy they name comes from the model, not from the user's library.
    policy_citations_removed = 0
    if not policy_context:
        for finding in findings_objects:
            if finding.policy_violations:
                policy_citations_removed += len(finding.policy_violations)
                finding.policy_violations = []
    # FR-COMP-08: every policy citation names a policy (and clause) the check
    # was given, and every affected clause exists, with a verbatim excerpt.
    # Unsourced findings stay in the score: dropping them would raise it on
    # the strength of a citation check, i.e. make the contract look safer
    # because the model failed to ground what it saw (NFR-01).
    citation_checks = verify_policy_citations(
        findings_objects, entries_from_context(policy_context), clauses, policy_scoped=bool(policy_context)
    )

    # FR-LAW-06: only citations of law the agents were given, quoted as it
    # is written, survive. Then the deterministic numeric-limit findings
    # (FR-LAW-07), whose citations are the limits' own quotes.
    citations = validate_citations(findings_objects, law)
    # A legal finding is its citation: verified above already, and one that
    # still loses it is dropped, never shown without its legal basis.
    validate_citations(legal_objects, law)
    findings_objects.extend(f for f in legal_objects if not f.uncited)
    rule_objects = []
    for data in rule_findings or []:
        try:
            rule_objects.append(ComplianceFinding(**data))
        except Exception as e:
            failed_checks.append(f"law rules: invalid rule finding ({type(e).__name__})")
    findings_objects.extend(rule_objects)
    if rule_objects:
        agents_used.append(AnalysisSource.RULE_ENGINE)

    # Calculate metrics: all from the findings (#44), not from the agents.
    counts = count_severities(findings_objects)
    critical_count, high_count = counts.critical, counts.high
    medium_count, low_count = counts.medium, counts.low
    overall_score = score_findings(findings_objects)

    # Calculate completeness score
    completeness_score = 1.0 - (sum(1 for f in findings_objects if f.finding_type == FindingType.MISSING_CLAUSE) * 0.15)
    
    # Ensure scores are between 0 and 1
    completeness_score = max(0.0, min(1.0, completeness_score))
    
    # Get domains analyzed
    domains_analyzed = list(set(f.domain for f in findings_objects))
    
    # Get missing critical clauses
    missing_critical = [f.title for f in findings_objects if f.finding_type == FindingType.MISSING_CLAUSE and f.severity == Severity.CRITICAL]
    
    metrics = ComplianceMetrics(
        overall_score=overall_score,
        completeness_score=completeness_score,
        total_findings=len(findings_objects),
        critical_count=critical_count,
        high_count=high_count,
        medium_count=medium_count,
        low_count=low_count,
        domains_analyzed=domains_analyzed,
        missing_critical_clauses=missing_critical
    )
    
    summary = summarize(counts, agents_run=len([a for a in agents_used if a != AnalysisSource.RULE_ENGINE]))

    if law_skipped and law_failed and not (domain_legal and domain_legal["failed_checks"]):
        failed_checks.append(f"law check: {law_skipped}")

    if failed_checks:
        # NFR-01: a partial result must say so, and must not be eligible for
        # approval — a clean score from the agents that DID run must never
        # let a check that never actually ran on some agents' turf get
        # waved through as APPROVE. Full "mark stale / re-run on demand" UX
        # is #25; this just keeps the recommendation honest in the meantime.
        summary += f" NOTE: {len(failed_checks)} check(s) failed to run, so this result is partial: {'; '.join(failed_checks)}."

    if rule_objects:
        summary += f" {len(rule_objects)} clause(s) exceed a limit set by law."
    legal_kept = [f for f in legal_objects if not f.uncited]
    if legal_kept:
        summary += f" The legal review found {len(legal_kept)} problem(s) under the law."
    if reasoning_report.get("suppletive_downgraded"):
        summary += (f" {reasoning_report['suppletive_downgraded']} departure(s) from a suppletive article were kept as allowed,"
                    " since the parties may set those aside.")
    if citations.dropped:
        summary += (f" {len(citations.dropped)} law citation(s) could not be verified and were removed"
                    f"{f'; {len(citations.uncited)} finding(s) are left without a verified legal basis' if citations.uncited else ''}.")

    if not policy_ids:
        summary += " No company policy was selected, so the contract was not checked against your policies."
    elif no_policy_match:
        summary += (f" None of the {len(policy_ids)} selected polic{'y has a clause' if len(policy_ids) == 1 else 'ies has a clause'}"
                    " that applies to this contract, so no policy finding was raised.")
    if policy_citations_removed:
        summary += f" {policy_citations_removed} policy citation(s) were removed because no policy was given to the check."
    if citation_checks.unsourced_findings:
        summary += (f" {citation_checks.unsourced_findings} finding(s) are AI observations not grounded in the selected"
                    " policies.")

    if law_skipped and not law_failed:
        # Not a failure (no law imported, or turned off), but the reader must
        # not take a policy-only check for a legal one.
        summary += f" Law was not checked: {law_skipped}."
    elif getattr(law, "coverage", None) == "partial":
        summary += f" Law coverage is partial: {law.coverage_reason}."
    elif getattr(law, "coverage", None) == "assumed" and getattr(law, "coverage_reason", None) and law is not None and not law_skipped:
        summary += f" {law.coverage_reason[0].upper()}{law.coverage_reason[1:]}."

    # A partial result, a breached legal limit or a legal-review finding is
    # never eligible for APPROVE, whatever the score says.
    recommendation = recommend(overall_score, counts, failed_checks=len(failed_checks),
                               rule_findings=len(rule_objects) + len(legal_kept))
    if getattr(law, "coverage", None) in ("partial", "not_covered"):
        # FR-LAW-09/16: the governing law itself was not checked.
        recommendation = "REVIEW_REQUIRED"
    if not policy_ids and law_skipped:
        # Neither a selected policy nor the law was checked: nothing the
        # findings could be grounded in, so never recommend approval.
        recommendation = "REVIEW_REQUIRED"

    # Required actions only
    required_actions = [f.title for f in findings_objects if f.severity in [Severity.CRITICAL, Severity.HIGH]]

    return ComplianceCheckResult(
        findings=findings_objects,
        metrics=metrics,
        contract_id=contract_id,
        analysis_timestamp=datetime.now(),
        agents_used=agents_used,
        failed_checks=failed_checks,
        executive_summary=summary,
        recommendation=recommendation,
        required_actions=required_actions[:10],  # Top 10 required actions
        law_check={
            "jurisdiction": getattr(law, "jurisdiction", None),
            # FR-LAW-09/16: covered | partial | not_covered | assumed.
            "coverage": getattr(law, "coverage", None),
            "not_covered_law": getattr(law, "not_covered_law", None),
            "coverage_reason": getattr(law, "coverage_reason", None),
            "articles": len(getattr(law, "articles", []) or []),
            # The graph slice the check used, for the contract's Law tab (FR-LAW-08).
            "used": [
                {"article_id": a.article_id, "role": a.role, "clause_ids": list(a.clause_ids), "replaced": a.replaced}
                for a in (getattr(law, "articles", []) or [])
            ],
            "skipped": law_skipped,
            "failed": law_failed,
            "citations": citations.as_dict(),
            "rule_findings": len(rule_objects),
            "reasoning": reasoning_report,
            "checklist": checklist_report,
            # FR-FIELD-05: each law domain's own run (status, clauses, articles).
            "domains": law_domains,
        },
        policy_check={
            "selected": len(policy_ids or []),
            "citations_removed": policy_citations_removed,
            "no_relevant_clauses": no_policy_match,
            "citation_checks": citation_checks.as_dict(),
        },
    )

def convert_clauses_for_compliance(clauses_data: List) -> List[ClauseWithCompliance]:
    """Convert clause dictionaries or objects to ClauseWithCompliance objects"""
    result = []
    for c in clauses_data:
        # Handle both dict and object formats
        if isinstance(c, dict):
            result.append(ClauseWithCompliance(
                clause_id=c.get("clause_id", ""),
                text=c.get("text", ""),
                heading=c.get("heading"),
                level=c.get("level", 0)
            ))
        else:
            result.append(ClauseWithCompliance(
                clause_id=c.clause_id,
                text=c.text,
                heading=c.heading,
                level=c.level
            ))
    return result


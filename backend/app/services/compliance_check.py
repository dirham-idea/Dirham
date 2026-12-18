import json
import time
from typing import Any, List, Optional, Dict
from beanie import PydanticObjectId
from pydantic import BaseModel, Field
from agno.agent import Agent
from agno.knowledge.knowledge import Knowledge
from agno.knowledge.embedder.ollama import OllamaEmbedder
from agno.vectordb.qdrant import Qdrant
from app.config import settings
from app.exceptions import LLMUnavailable
from app.logger import logger
from app.services.embedding import TextDocumentProcessor
from app.services.llm import agent_model_kwargs, classify_llm_error, llm_call_timeout
from app.models.policy import Template
from duckduckgo_search import DDGS
from datetime import datetime
from enum import Enum
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
import asyncio

from app.services.law_citations import validate_citations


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
    EXTERNAL_REVIEW_AGENT = "external_review_agent"
    ORCHESTRATOR = "orchestrator"

# ============= MODELS =============

class PolicyReference(BaseModel):
    """Reference to specific company policy"""
    policy_name: str
    requirement: str
    section: Optional[str] = None

class LawReference(BaseModel):
    """A law article a finding relies on (FR-LAW-05). article_id must come
    from the prompt's law block; #26 verifies it and the quote."""
    article_id: str
    quote: Optional[str] = None


class AffectedClause(BaseModel):
    """Clause(s) affected by this finding"""
    clause_id: str
    heading: Optional[str] = None
    excerpt: Optional[str] = Field(None, max_length=200)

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

class ComplianceMetrics(BaseModel):
    """Detailed metrics about the compliance check"""
    overall_score: float = Field(ge=0.0, le=1.0)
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

class ClauseWithCompliance(BaseModel):
    clause_id: str
    text: str
    heading: Optional[str] = None
    level: int

def create_base_knowledge(collection_name: str = "company_policies"):
    # Nothing writes to this agno collection (selected policies are injected
    # as context instead), but its vector size must follow the embed model:
    # an existing 768-dim collection would reject bge-m3's 1024-dim queries.
    collection_name = f"{collection_name}_{settings.EMBED_DIM}"
    vector_db = Qdrant(
        collection=collection_name,
        url=settings.QDRANT_URL,
        embedder=OllamaEmbedder(
            id=settings.OLLAMA_EMBED_MODEL,
            dimensions=settings.EMBED_DIM,
            host=settings.OLLAMA_BASE_URL,
        ),
    )
    knowledge_base = Knowledge(
        vector_db=vector_db,
        max_results=5,
    )
    return knowledge_base


def create_compliance_agent(collection_name: str = "company_policies", with_knowledge: bool = True) -> Agent:
    knowledge_base = create_base_knowledge(collection_name) if with_knowledge else None
    return Agent(
        name="ComplianceChecker",
        **agent_model_kwargs("primary", settings.LLM_REASONING_COMPLIANCE),
        instructions=[
            "You are a contract compliance expert checking against company policies.",
            "Review each clause against the company policies provided to you (either retrieved from the knowledge base or supplied directly in the prompt).",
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
            "- policy_violations: list of violated policies with policy_name, requirement, section (optional)",
            "- law_references: list of {article_id, quote} for law articles the finding relies on (empty if none)",
            "- remediation_actions: list of actions with action_type, description, priority (INTEGER 1-5, NOT string)",
            "- business_consequence: what could happen if not fixed",
            "- source: 'compliance_agent'",
            "",
            "If the prompt includes a 'Company Policies' block, each entry is prefixed like '[Policy: <name> | ...]' —",
            "use that exact <name> as policy_name in policy_violations so findings trace back to the right saved policy.",
            "If the prompt includes an 'Applicable law' block, each entry starts with '[Law article_id=<id> | ...]'.",
            "That block is LAW, not company policy: cite it only in law_references, with that exact article_id and a quote copied word for word from its text. Never cite an article that is not in the block.",
            "CRITICAL: clause_id MUST be a STRING (e.g., '1', '2.1'), priority MUST be an INTEGER 1-5",
            "Calculate compliance score: 1.0 = fully compliant, 0.0 = completely non-compliant.",
            "Search the knowledge base for relevant company policies before assessing each clause.",
            "Your output MUST be a JSON object: {'findings': [...], 'compliance_score': 0.85}"
        ],
        knowledge=knowledge_base,
        search_knowledge=with_knowledge,
        stream=False,
    )


def create_tariff_agent(collection_name: str = "company_policies", with_knowledge: bool = True) -> Agent:
    knowledge_base = create_base_knowledge(collection_name) if with_knowledge else None
    return Agent(
        name="TariffManagementAgent",
        **agent_model_kwargs("primary", settings.LLM_REASONING_COMPLIANCE),
        instructions=[
            "You are a Tariff and Financial Risk expert checking against company policies.",
            "Review each clause for financial risks, missing tariff classifications, and cost-protection issues.",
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
            "- policy_violations: list of violated policies with policy_name, requirement, section (optional)",
            "- law_references: list of {article_id, quote} for law articles the finding relies on (empty if none)",
            "- remediation_actions: list of actions with action_type, description, priority (INTEGER 1-5, NOT string)",
            "- business_consequence: financial impact if not fixed",
            "- source: 'tariff_agent'",
            "",
            "If the prompt includes a 'Company Policies' block, each entry is prefixed like '[Policy: <name> | ...]' —",
            "use that exact <name> as policy_name in policy_violations so findings trace back to the right saved policy.",
            "If the prompt includes an 'Applicable law' block, each entry starts with '[Law article_id=<id> | ...]'.",
            "That block is LAW, not company policy: cite it only in law_references, with that exact article_id and a quote copied word for word from its text. Never cite an article that is not in the block.",
            "CRITICAL: clause_id MUST be a STRING (e.g., '1', '2.1'), priority MUST be an INTEGER 1-5",
            "Calculate compliance score: 1.0 = fully compliant, 0.0 = completely non-compliant.",
            "Search the knowledge base for relevant financial policies before assessing.",
            "Your output MUST be a JSON object: {'findings': [...], 'compliance_score': 0.85}"
        ],
        knowledge=knowledge_base,
        search_knowledge=with_knowledge,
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
            "Calculate compliance score: 1.0 = fully compliant, 0.0 = completely non-compliant.",
            "Your output MUST be a JSON object: {'findings': [...], 'compliance_score': 0.85}"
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
Company Policies (use these as the source of truth instead of your knowledge base):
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
            return {"findings": [], "compliance_score": None, "error": "Agent returned no usable output"}

        if raw_output.startswith("```"):
            raw_output = raw_output.split("\n", 1)[1]
            raw_output = raw_output.rsplit("```", 1)[0]
            raw_output = raw_output.strip()

        data = json.loads(raw_output)
        logger.info(f"[{agent.name}] model={agent.model.id} completed in {time.monotonic() - started:.1f}s for contract {contract_id}")
        return data

    except Exception as e:
        logger.error(f"[{agent.name}] model={agent.model.id} failed after {time.monotonic() - started:.1f}s for contract {contract_id}: {e}")
        # NFR-01: a broken/timed-out agent must never look like a passing
        # (compliance_score=1.0) or empty-but-clean check. compliance_score
        # is None here specifically so check_compliance() can tell "ran and
        # found nothing" apart from "didn't run".
        return {"findings": [], "compliance_score": None, "error": str(e)}


def check_compliance_risks(
    clauses: List[ClauseWithCompliance], contract_id: str, policy_context: Optional[str] = None,
    law_context: Optional[str] = None,
) -> Dict:
    logger.info(f"Checking compliance risks for contract {contract_id}, clauses: {len(clauses)}")
    risk_agent = create_compliance_agent(with_knowledge=policy_context is None)
    return _run_specialist_agent(risk_agent, clauses, contract_id, AnalysisSource.COMPLIANCE_AGENT, policy_context, law_context)


def check_tariff_risks(
    clauses: List[ClauseWithCompliance], contract_id: str, policy_context: Optional[str] = None,
    law_context: Optional[str] = None,
) -> Dict:
    logger.info(f"Checking tariff risks for contract {contract_id}, clauses: {len(clauses)}")
    tariff_agent = create_tariff_agent(with_knowledge=policy_context is None)
    return _run_specialist_agent(tariff_agent, clauses, contract_id, AnalysisSource.TARIFF_AGENT, policy_context, law_context)


def check_external_context_risks(clauses: List[ClauseWithCompliance], contract_id: str) -> Dict:
    logger.info(f"Checking external context risks for contract {contract_id}, clauses: {len(clauses)}")
    risk_review_agent = create_risk_review_agent()
    return _run_specialist_agent(risk_review_agent, clauses, contract_id, AnalysisSource.EXTERNAL_REVIEW_AGENT)


async def _fetch_policy_context(policy_ids: List[str], query_text: str, top_k: Optional[int] = None) -> str:
    result = await TextDocumentProcessor.retrieve_clauses_by_template_ids(policy_ids, query_text, top_k=top_k)
    if not result.success or not result.data:
        return ""

    # Resolve template_id -> the user-facing policy name (their saved/custom name),
    # so findings can cite the actual library entry instead of a generic label.
    # policy_ids is already validated (format + ownership) by the caller
    # (compliance_check_endpoint) before a job is even created, but this
    # filters defensively rather than assuming that always holds.
    valid_ids = [tid for tid in policy_ids if PydanticObjectId.is_valid(tid)]
    templates = await Template.find({"_id": {"$in": [PydanticObjectId(tid) for tid in valid_ids]}}).to_list()
    name_by_id = {str(t.id): t.name for t in templates}

    return "\n".join(
        f"[Policy: {name_by_id.get(clause.template_id, 'Unknown Policy')} | {clause.policy_type} - {clause.country}] "
        f"{clause.title}: {clause.text}"
        for clause in result.data
    )


async def resolve_policy_context(
    policy_ids: List[str], clauses: List[ClauseWithCompliance], top_k: Optional[int] = None
) -> str:
    """
    Fetch clauses from the selected policy templates (Qdrant, filtered by
    template_id) and format them as agent context.

    Must run on the caller's event loop (the worker job awaits it before
    handing check_compliance to a thread). It used to run via asyncio.run()
    inside that thread — a second event loop — and the shared AsyncMongoClient
    / AsyncQdrantClient, bound to the worker's loop, failed there ("Cannot use
    AsyncMongoClient in different event loop", or an empty result), so every
    policy-scoped compliance check failed.
    """
    query_text = "\n".join(c.text for c in clauses)[:4000]
    return await _fetch_policy_context(policy_ids, query_text, top_k)


def check_compliance(
    clauses: List[ClauseWithCompliance],
    contract_id: str,
    collection_name: str = "company_policies",
    policy_ids: Optional[List[str]] = None,
    policy_context: Optional[str] = None,
    law_context: Optional[str] = None,
    law_skipped: Optional[str] = None,
    law_failed: bool = False,
    law: Optional[Any] = None,
    rule_findings: Optional[List[Dict[str, Any]]] = None,
) -> ComplianceCheckResult:
    """
    Main compliance checking function that orchestrates multiple specialist agents,
    one at a time.

    When policy_ids is provided, the selected policy templates' clauses (embedded in Qdrant,
    filtered by template_id) are fetched and injected directly into the agent prompts, scoping
    the check to that specific policy set instead of the global knowledge base.
    """
    agents_used = []
    failed_checks = []
    all_findings = []
    scores = []

    # policy_context is resolved by the caller on its own event loop (see
    # resolve_policy_context) — never fetched from this worker thread.
    if policy_ids and not policy_context:
        # The user explicitly scoped this check to specific policies, but
        # retrieval came back with nothing (either those policies have no
        # indexed clauses, or Qdrant/the embedding lookup failed). Silently
        # falling through would run the agents with with_knowledge=False and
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
    # max_workers=1 (not 2) deliberately serializes the compliance and tariff
    # agents rather than running them in parallel — both hit the same single
    # local Ollama instance, and running them concurrently was directly
    # observed causing CPU/heat spikes and pushing agents past their own
    # timeout under contention. This takes longer wall-clock per job but
    # keeps peak load to one LLM call at a time.
    with ThreadPoolExecutor(max_workers=1) as executor:
        compliance_future = executor.submit(check_compliance_risks, clauses, contract_id, policy_context, law_context)
        tariff_future = executor.submit(check_tariff_risks, clauses, contract_id, policy_context, law_context)

        # Collect results with timeout (150 seconds per agent — was 30s,
        # then 90s. A real measured run took ~131s under normal load, so 90s
        # was still too tight even without contention; this leaves headroom
        # above that measured figure.
        # The agents run one after the other (max_workers=1), so the Nth
        # agent's wait must cover the ones queued ahead of it — a flat
        # per-future timeout expired the tariff agent while it was still
        # waiting its turn. Sized from the active provider's per-call
        # ceiling (Brev thinking calls get BREV_LLM_TIMEOUT) plus headroom.
        agent_timeout = llm_call_timeout() + 30
        for position, (future, source, name) in enumerate([
            (compliance_future, AnalysisSource.COMPLIANCE_AGENT, "Compliance"),
            (tariff_future, AnalysisSource.TARIFF_AGENT, "Tariff"),
        ], start=1):
            try:
                result = future.result(timeout=agent_timeout * position)
                if result.get("error") or result.get("compliance_score") is None:
                    # The agent ran but failed internally (see
                    # _run_specialist_agent) — exclude it from the score
                    # average instead of quietly blending in a score that
                    # was never actually computed (NFR-01).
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
                scores.append(result["compliance_score"])
                agents_used.append(source)
            except FutureTimeoutError:
                logger.error(f"{name} agent timed out after {agent_timeout} seconds")
                failed_checks.append(f"{name}: timed out after {agent_timeout} seconds")
            except Exception as e:
                logger.error(f"{name} agent error: {e}")
                failed_checks.append(f"{name}: {e}")

    if not agents_used:
        # Every agent timed out or errored — no analysis actually happened.
        # Previously this fell through to overall_score = 1.0 ("fully
        # compliant") purely because `scores` was empty, which meant a
        # contract could get silently marked APPROVED without a single
        # clause ever being checked. Failing loudly here means the job (and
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
    
    # FR-LAW-06: only citations of law the agents were given, quoted as it
    # is written, survive. Then the deterministic numeric-limit findings
    # (FR-LAW-07), whose citations are the limits' own quotes.
    citations = validate_citations(findings_objects, law)
    rule_objects = []
    for data in rule_findings or []:
        try:
            rule_objects.append(ComplianceFinding(**data))
        except Exception as e:
            failed_checks.append(f"law rules: invalid rule finding ({type(e).__name__})")
    findings_objects.extend(rule_objects)
    if rule_objects:
        agents_used.append(AnalysisSource.RULE_ENGINE)

    # Calculate metrics
    critical_count = sum(1 for f in findings_objects if f.severity == Severity.CRITICAL)
    high_count = sum(1 for f in findings_objects if f.severity == Severity.HIGH)
    medium_count = sum(1 for f in findings_objects if f.severity == Severity.MEDIUM)
    low_count = sum(1 for f in findings_objects if f.severity == Severity.LOW)
    
    # Calculate overall score (weighted average)
    overall_score = sum(scores) / len(scores) if scores else 1.0
    
    # Calculate completeness score
    completeness_score = 1.0 - (sum(1 for f in findings_objects if f.finding_type == FindingType.MISSING_CLAUSE) * 0.15)
    
    # Ensure scores are between 0 and 1
    completeness_score = max(0.0, min(1.0, completeness_score))
    overall_score = max(0.0, min(1.0, overall_score))
    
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
    
    # Generate executive summary
    if overall_score >= 0.9 and not rule_objects:
        summary = f"Contract is highly compliant with {len(findings_objects)} findings identified. Minimal risk detected."
        recommendation = "APPROVE"
    elif overall_score >= 0.7:
        summary = f"Contract has moderate compliance with {len(findings_objects)} findings, including {critical_count} critical issues."
        recommendation = "REVIEW_REQUIRED"
    else:
        summary = f"Contract has significant compliance issues with {len(findings_objects)} findings, including {critical_count} critical and {high_count} high severity issues."
        recommendation = "REVIEW_REQUIRED"

    if law_skipped and law_failed:
        failed_checks.append(f"law check: {law_skipped}")

    if failed_checks:
        # NFR-01: a partial result must say so, and must not be eligible for
        # approval — a clean score from the agents that DID run must never
        # let a check that never actually ran on some agents' turf get
        # waved through as APPROVE. Full "mark stale / re-run on demand" UX
        # is #25; this just keeps the recommendation honest in the meantime.
        summary += f" NOTE: {len(failed_checks)} check(s) failed to run and are excluded from this score: {'; '.join(failed_checks)}."
        recommendation = "REVIEW_REQUIRED"

    if rule_objects:
        # A breached legal limit is never eligible for APPROVE, whatever the agents scored.
        summary += f" {len(rule_objects)} clause(s) exceed a limit set by law."
        recommendation = "REVIEW_REQUIRED"
    if citations.dropped:
        summary += (f" {len(citations.dropped)} law citation(s) could not be verified and were removed"
                    f"{f'; {len(citations.uncited)} finding(s) are left without a verified legal basis' if citations.uncited else ''}.")

    if law_skipped and not law_failed:
        # Not a failure (no law imported, or turned off), but the reader must
        # not take a policy-only check for a legal one.
        summary += f" Law was not checked: {law_skipped}."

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


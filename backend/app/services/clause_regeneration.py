"""FR-AI-07: regenerating a clause. Returns a proposed rewrite without
saving anything — the caller only persists it via
ContractRepository.update_clause after the user confirms (see
api/contract.py's regenerate + PATCH clauses endpoints)."""
import time
from typing import List, Optional

from agno.agent import Agent
from pydantic import BaseModel, Field

from app.config import settings
from app.logger import logger
from app.models.documentUploaded import ContractDocument
from app.services.compliance_check import ClauseWithCompliance, resolve_policy_context
from app.services.llm import agent_model_kwargs, classify_llm_error, structured_content


class ClauseRegenerationResult(BaseModel):
    text: str = Field(description="The rewritten clause text")
    rationale: str = Field(description="1-3 sentence explanation of what changed and why")
    addressed_finding_ids: List[str] = Field(
        default_factory=list,
        description="finding_id values, from the findings given in the prompt, that this rewrite addresses",
    )


REGENERATION_GUIDELINES: List[str] = [
    "You are an expert contract drafter rewriting a single clause.",
    "You are given the clause's current text, any compliance findings raised against it, and (if provided) the company's own policy text on this topic.",
    "Rewrite the clause to resolve the findings and align with the policy text, while preserving whatever the clause was already doing correctly.",
    "Keep the same general scope and party structure as the original — you are fixing the clause, not replacing it with an unrelated one.",
    "text: the complete rewritten clause, ready to replace the original as-is.",
    "rationale: 1-3 sentences explaining what changed and why, written for the person deciding whether to accept it.",
    "addressed_finding_ids: the finding_id values (given to you in the prompt) that this rewrite actually resolves. Only include IDs you were given — never invent one.",
    "If no findings or policy text were provided, improve the clause's clarity and enforceability on general legal drafting principles, and leave addressed_finding_ids empty.",
]


def create_regeneration_agent() -> Agent:
    return Agent(
        name="ClauseRegenerationAgent",
        **agent_model_kwargs("primary", settings.LLM_REASONING_REGENERATION),
        instructions=REGENERATION_GUIDELINES,
        stream=False,
        output_schema=ClauseRegenerationResult,
    )


def _clause_findings(contract: ContractDocument, clause_id: str) -> list[dict]:
    """Real findings for this clause, filtered from contract.risks by
    affected_clauses[].clause_id (FR-AI-08) — never invented client-side."""
    findings = []
    for finding in contract.risks or []:
        affected = finding.get("affected_clauses") or []
        if any(a.get("clause_id") == clause_id for a in affected):
            findings.append(finding)
    return findings


def _finding_line(f: dict) -> str:
    line = f"- [{f.get('finding_id')}] ({f.get('severity')}) {f.get('title')}: {f.get('description')}"
    # A law finding carries the article it rests on and, from the legal
    # review (FR-LAW-14), a compliant wording: both guide the rewrite, which
    # the user still confirms on a diff (FR-AI-07).
    for ref in f.get("law_references") or []:
        if ref.get("quote"):
            line += f"\n  Law {ref.get('article_id')}: « {ref['quote']} »"
    if f.get("proposed_text"):
        line += f"\n  Proposed compliant wording: {f['proposed_text']}"
    return line


def _build_prompt(clause_text: str, heading: Optional[str], findings: list[dict], policy_context: Optional[str]) -> str:
    findings_block = "None."
    if findings:
        findings_block = "\n".join(_finding_line(f) for f in findings)

    policy_block = "None provided."
    if policy_context:
        policy_block = policy_context

    return f"""Clause heading: {heading or 'Untitled'}

Current clause text:
{clause_text}

Compliance findings against this clause:
{findings_block}

Company policy text on this topic:
{policy_block}

Rewrite this clause per your instructions.
"""


async def regeneration_policy_context(contract: ContractDocument, clause_id: str) -> Optional[str]:
    """The contract's selected-policy text for one clause, resolved on the
    request's own event loop — before regenerate_clause is handed to a
    thread, since the shared Mongo/Qdrant clients can't be used from there
    (see compliance_check.resolve_policy_context)."""
    target = next((c for c in (contract.clauses or []) if c.clause_id == clause_id), None)
    if target is None or not contract.policy_ids:
        return None
    cwc = [
        ClauseWithCompliance(
            clause_id=target.clause_id,
            text=target.text,
            heading=target.heading,
            level=target.level,
        )
    ]
    return await resolve_policy_context(contract.policy_ids, cwc)


def regenerate_clause(
    contract: ContractDocument, clause_id: str, policy_context: Optional[str] = None
) -> ClauseRegenerationResult:
    target = next((c for c in (contract.clauses or []) if c.clause_id == clause_id), None)
    if target is None:
        raise ValueError(f"Clause '{clause_id}' not found on this contract")

    findings = _clause_findings(contract, clause_id)


    prompt = _build_prompt(target.text, target.heading, findings, policy_context)

    agent = create_regeneration_agent()
    started = time.monotonic()
    try:
        response = agent.run(prompt)
    except Exception as e:
        logger.error(f"[ClauseRegenerationAgent] model={agent.model.id} failed after {time.monotonic() - started:.1f}s: {e}")
        raise classify_llm_error(e) from e
    logger.info(f"[ClauseRegenerationAgent] model={agent.model.id} completed in {time.monotonic() - started:.1f}s")

    result: ClauseRegenerationResult = structured_content(response, ClauseRegenerationResult, "ClauseRegenerationAgent")

    # Only echo back finding IDs that were actually given to the model —
    # never trust it not to invent one (FR-AI-07's "return only finding IDs
    # that actually exist").
    valid_ids = {str(f.get("finding_id")) for f in findings if f.get("finding_id")}
    result.addressed_finding_ids = [str(fid) for fid in result.addressed_finding_ids if str(fid) in valid_ids]
    return result

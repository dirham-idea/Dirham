"""Owner decisions and requirements (FR-REV-05/06): the rules that do not
need a database, and how decisions follow a contract into its next version
(through the review round, #78)."""
from __future__ import annotations

import asyncio
from typing import Any, Iterable, Optional

from app.dto.contract_facts import FACT_SCHEMAS
from app.models.owner_feedback import DISMISSING, DecisionKind, FindingDecision, OwnerRequirement
from app.models.review_round import ReviewRound
from app.services import requirement_check as rc
from app.services import round_reconciliation as rr
from app.services.llm import llm_call_timeout

MAX_JUSTIFICATION = 1000
MAX_EXPECTED = 300
MAX_TOPIC = 80


def fact_keys() -> set[str]:
    """Every contract fact a requirement bound may name (FR-LAW-13)."""
    return {key for schema in FACT_SCHEMAS.values() for key in schema.model_fields}


def decision_error(decision: DecisionKind, justification: Optional[str]) -> Optional[str]:
    """Why a decision is refused, or None."""
    text = (justification or "").strip()
    if decision in DISMISSING and not text:
        return "Give a reason when you mark a finding acceptable or a false positive."
    if len(text) > MAX_JUSTIFICATION:
        return f"Keep the reason under {MAX_JUSTIFICATION} characters."
    return None


def requirement_error(
    target_clause_id: Optional[str], target_topic: Optional[str], expected: Optional[str], bound_fact: Optional[str],
    clause_ids: Iterable[str],
) -> Optional[str]:
    """Why a requirement is refused, or None. It names one target: a clause
    of the contract or a short topic."""
    if bool(target_clause_id) == bool((target_topic or "").strip()):
        return "Target either one clause or one topic."
    if target_clause_id and target_clause_id not in set(clause_ids):
        return f"Clause {target_clause_id} is not in this contract."
    if target_topic and len(target_topic.strip()) > MAX_TOPIC:
        return f"Keep the topic under {MAX_TOPIC} characters."
    text = (expected or "").strip()
    if not text:
        return "Say what you expect from the next version."
    if len(text) > MAX_EXPECTED:
        return f"Keep the expectation under {MAX_EXPECTED} characters."
    if bound_fact is not None and bound_fact not in fact_keys():
        return f"Unknown contract fact: {bound_fact}."
    return None


def carry_plan(round_findings: list[dict[str, Any]], decisions_by_fp: dict[str, FindingDecision]) -> list[tuple[dict, FindingDecision]]:
    """Which earlier decisions follow into the new version: only those on a
    `carried` finding (same clause text, same finding). A `persisting` one is
    asked again, since the clause changed under it."""
    plan = []
    for f in round_findings:
        if f.get("status") != rr.CARRIED:
            continue
        previous = decisions_by_fp.get(f.get("previous_fingerprint") or "")
        if previous is not None:
            plan.append((f, previous))
    return plan


def annotate_round(round_findings: list[dict[str, Any]], decisions_by_fp: dict[str, FindingDecision]) -> None:
    """Adds the earlier decision to each round finding it concerns, so the
    report can say "kept", "decide again" or "dismissed earlier, back"."""
    for f in round_findings:
        previous = decisions_by_fp.get(f.get("previous_fingerprint") or f.get("fingerprint") or "")
        if previous is None:
            continue
        f["previous_decision"] = previous.decision.value
        f["previous_decision_by"] = previous.author_name
        f["decision_carried"] = f.get("status") == rr.CARRIED


async def decisions_for(contract_id: str, version: int) -> dict[str, FindingDecision]:
    rows = await FindingDecision.find(
        FindingDecision.contract_id == contract_id, FindingDecision.version == version
    ).to_list()
    return {d.fingerprint: d for d in rows}


async def dismissed_fingerprints(contract_id: str, before_version: int) -> set[str]:
    rows = await FindingDecision.find(
        FindingDecision.contract_id == contract_id, FindingDecision.version < before_version,
    ).to_list()
    return {d.fingerprint for d in rows if d.decision in DISMISSING}


async def requirement_clause_ids(contract_id: str, from_version: int) -> set[str]:
    """Clauses targeted by requirements written for a version after
    `from_version`: changes there were asked for (FR-REV-04)."""
    rows = await OwnerRequirement.find(
        OwnerRequirement.contract_id == contract_id, OwnerRequirement.for_version > from_version,
    ).to_list()
    return {r.target_clause_id for r in rows if r.target_clause_id}


async def carry_decisions(contract_id: str, to_version: int, plan: list[tuple[dict, FindingDecision]]) -> None:
    for f, previous in plan:
        exists = await FindingDecision.find_one(
            FindingDecision.contract_id == contract_id, FindingDecision.version == to_version,
            FindingDecision.fingerprint == f["fingerprint"],
        )
        if exists:
            continue
        await FindingDecision(
            org_id=previous.org_id, contract_id=contract_id, version=to_version, fingerprint=f["fingerprint"],
            decision=previous.decision, justification=previous.justification, author_id=previous.author_id,
            author_name=previous.author_name, carried_from_version=previous.carried_from_version or previous.version,
        ).insert()


async def apply_requirement_check(round_: ReviewRound, clauses: list[Any], facts: Optional[dict[str, Any]]) -> ReviewRound:
    """FR-REV-06: checks the requirements written for a version after the
    round's starting one against the new version, and stores the results on
    the round. A model failure or timeout leaves every result that needed it
    `not_checked`, with the error, never `met`."""
    requirements = await OwnerRequirement.find(
        OwnerRequirement.contract_id == round_.contract_id, OwnerRequirement.for_version > round_.from_version,
    ).sort("created_at").to_list()
    if not requirements:
        round_.requirement_results, round_.requirement_check = [], {"status": "none"}
    else:
        clause_dicts = [
            c if isinstance(c, dict) else {"clause_id": c.clause_id, "heading": c.heading, "text": c.text}
            for c in clauses or []
        ]
        try:
            results = await asyncio.wait_for(
                asyncio.to_thread(rc.check_requirements, requirements, clause_dicts, facts),
                timeout=llm_call_timeout() + 30,
            )
            round_.requirement_results, round_.requirement_check = results, {"status": "done"}
        except asyncio.TimeoutError:
            round_.requirement_results, round_.requirement_check = rc.not_checked(
                requirements, facts, "The requirement check timed out."
            )
        except Exception as e:  # noqa: BLE001 - every failure must end as not_checked
            round_.requirement_results, round_.requirement_check = rc.not_checked(
                requirements, facts, getattr(e, "message", None) or str(e)
            )
        texts = {str(r.id): r for r in requirements}
        for result in round_.requirement_results:
            r = texts.get(result["requirement_id"])
            if r is not None:
                result.update(expected=r.expected, target_clause_id=r.target_clause_id, target_topic=r.target_topic)
    await round_.save()
    return round_

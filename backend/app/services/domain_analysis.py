"""Per-domain law analysis (FR-FIELD-04/05, #50).

The law pipeline used to run once per contract over every retrieved
article. Here it runs once per law domain of the routing plan (#49), in a
fixed order (specialists in registry order, the base domain last), each
domain with:

- only the clauses routed to it (the base domain gets every clause);
- only its own articles: retrieval and the numeric limits filtered by
  `domain` + jurisdiction + in force (`resolve_law_context(domains=[slug])`);
- its own rules (numeric limits), legal reasoning and checklist.

The checklist is the one exception to "routed clauses only": it asks
whether the *contract* holds a mandatory element, and an element can sit in
a clause routed elsewhere (a salary clause in a services agreement). Given
only the routed clauses it would report present elements as missing, so it
reads every clause but checks only the domain's own elements.

A domain that fails is recorded as failed and its results are left out
(FR-COMP-05); the other domains are kept. Mongo/Qdrant/graph data are
resolved on the caller's loop; only the agents run in threads.
"""
import asyncio
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, Iterable, List, Optional

from app.config import settings
from app.logger import logger
from app.services.law_domains import DomainRegistry
from app.services.law_retrieval import LawArticleContext, LawContext
from app.services.legal_reasoning import run_checklist, run_legal_reasoning
from app.services.rule_engine import evaluate_law_limits

DOMAIN_STATUSES = ("pending", "running", "done", "failed", "stale", "not_covered")
# vLLM batches parallel requests; Ollama runs one at a time and heats the
# laptop (NFR-05), so it never gets more than one domain at once.
PARALLEL_PROVIDERS = ("brev", "openai-compatible")
LAW_SOURCES = ("rule_engine", "legal_reasoning_agent", "law_checklist")


def effective_concurrency() -> int:
    wanted = max(1, int(settings.LAW_DOMAIN_CONCURRENCY or 1))
    return wanted if settings.LLM_PROVIDER in PARALLEL_PROVIDERS else 1


def domain_order(plan_clauses: Dict[str, List[dict]], reg: DomainRegistry) -> List[str]:
    """Every domain the plan routes a clause to, specialists in registry
    order, the base domain last (it always runs: every clause is its)."""
    used = {e["domain"] for entries in plan_clauses.values() for e in entries}
    specialists = [d.slug for d in reg.domains if not d.is_base and d.slug in used]
    return specialists + [reg.base.slug]


def clauses_for(slug: str, plan_clauses: Dict[str, List[dict]], clauses: List[Any], reg: DomainRegistry) -> List[Any]:
    if slug == reg.base.slug:
        return list(clauses)
    ids = {cid for cid, entries in plan_clauses.items() if any(e["domain"] == slug for e in entries)}
    return [c for c in clauses if str(c.clause_id) in ids]


def domain_name(slug: str, reg: DomainRegistry) -> str:
    d = reg.get(slug)
    return d.name if d else slug


@dataclass
class DomainRun:
    slug: str
    clause_ids: List[str]
    status: str = "pending"
    law: Optional[LawContext] = None
    rule_findings: List[Dict[str, Any]] = field(default_factory=list)
    legal_findings: List[Dict[str, Any]] = field(default_factory=list)
    reasoning: Dict[str, Any] = field(default_factory=dict)
    checklist: Dict[str, Any] = field(default_factory=dict)
    failed_checks: List[str] = field(default_factory=list)
    error: Optional[str] = None
    duration_s: float = 0.0
    # Set when the run crashed (not a reported failure such as the graph
    # being down): the caller decides whether every domain crashing on the
    # same outage fails the whole job.
    exception: Optional[BaseException] = None

    @property
    def findings(self) -> List[Dict[str, Any]]:
        return self.rule_findings + self.legal_findings

    def record(self) -> Dict[str, Any]:
        """What the contract keeps for this domain (law_domains[slug])."""
        law = self.law
        return {
            "status": self.status,
            "clause_ids": self.clause_ids,
            "articles": len(law.articles) if law else 0,
            "skipped": law.skipped if law else None,
            "findings": len(self.findings),
            "reasoning": self.reasoning.get("status"),
            "checklist": self.checklist.get("status"),
            "error": self.error,
            "duration_s": round(self.duration_s, 2),
            "stale": False,
            "finished_at": datetime.now(timezone.utc).isoformat(),
        }


Resolver = Callable[..., Awaitable[LawContext]]


async def run_domain(
    slug: str,
    clauses: List[Any],
    all_clauses: List[Any],
    *,
    resolve: Resolver,
    qdrant: Any,
    graph_driver_factory: Any,
    category: Optional[str],
    coverage: Any,
) -> DomainRun:
    run = DomainRun(slug=slug, clause_ids=[str(c.clause_id) for c in clauses], status="running")
    started = time.monotonic()
    try:
        law = await resolve(clauses, qdrant, graph_driver_factory, domains=[slug], category=category, coverage=coverage)
        run.law = law
        if law.coverage == "not_covered":
            run.status = "not_covered"
            return run
        if law.failed:
            run.status, run.error = "failed", law.skipped
            return run
        run.rule_findings = evaluate_law_limits(clauses, law.limits)
        skipped = {"status": "skipped", "reason": law.skipped or "no law article was retrieved"}
        run.reasoning, run.checklist = dict(skipped), dict(skipped)
        if not law.skipped:
            # The two reviews read the same law and never each other's
            # output, so they run side by side: one after the other, the
            # domain took the sum of both.
            (r_found, run.reasoning, r_failed), (c_found, run.checklist, c_failed) = await asyncio.gather(
                asyncio.to_thread(run_legal_reasoning, clauses, law),
                asyncio.to_thread(run_checklist, all_clauses, law),
            )
            run.legal_findings += r_found + c_found
            run.failed_checks += r_failed + c_failed
        broken = [r for r in (run.reasoning, run.checklist) if r.get("status") == "failed"]
        if broken:
            run.status = "failed"
            run.error = broken[0].get("error") or "; ".join(run.failed_checks) or "the legal review did not run"
        else:
            run.status = "done"
    except Exception as e:  # noqa: BLE001 - one domain's crash never takes the others down
        run.status = "failed"
        run.error = getattr(e, "message", None) or f"{type(e).__name__}: {e}"
        run.exception = e
    finally:
        run.duration_s = time.monotonic() - started
        for f in run.findings:
            f["law_domain"] = slug
            # Ids are numbered per run (LAW-001…): unique across domains.
            f["finding_id"] = f"{slug}:{f.get('finding_id')}"
        logger.info(
            f"[law-domain] {slug} status={run.status} clauses={len(clauses)} "
            f"articles={len(run.law.articles) if run.law else 0} findings={len(run.findings)} "
            f"{run.duration_s:.1f}s{f' error={run.error}' if run.error else ''}"
        )
    return run


async def run_domains(
    order: List[str],
    plan_clauses: Dict[str, List[dict]],
    clauses: List[Any],
    reg: DomainRegistry,
    *,
    progress: Optional[Callable[[str], Awaitable[None]]] = None,
    **kwargs: Any,
) -> List[DomainRun]:
    """Specialists first (at most effective_concurrency() at once), then the
    base domain. Results come back in `order`, whatever finished first."""
    base = reg.base.slug
    limit = asyncio.Semaphore(effective_concurrency())

    async def one(slug: str) -> DomainRun:
        scoped = clauses_for(slug, plan_clauses, clauses, reg)
        async with limit:
            if progress:
                await progress(f"{domain_name(slug, reg)}: checking {len(scoped)} clause(s)…")
            return await run_domain(slug, scoped, clauses, **kwargs)

    specialists = [s for s in order if s != base]
    runs = list(await asyncio.gather(*(one(s) for s in specialists)))
    if base in order:
        runs.append(await one(base))
    return runs


def _finding_key(f: Dict[str, Any]) -> tuple:
    clauses = sorted(str(c.get("clause_id")) for c in f.get("affected_clauses") or [] if isinstance(c, dict))
    articles = sorted(str(r.get("article_id")) for r in f.get("law_references") or [] if isinstance(r, dict))
    return (f.get("source"), f.get("finding_type"), f.get("legal_verdict"), tuple(clauses), tuple(articles))


def _distinct(findings: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """An article filed under two domains (`also_domains`) gives the same
    finding in both runs: kept once, from the first domain in run order,
    listing every domain that raised it (`law_domains`). Merging different
    findings about one clause is the aggregator's (#51)."""
    seen: Dict[tuple, Dict[str, Any]] = {}
    out = []
    for f in findings:
        key = _finding_key(f)
        if key in seen:
            kept = seen[key]
            if f.get("law_domain") not in kept["law_domains"]:
                kept["law_domains"].append(f.get("law_domain"))
            continue
        f["law_domains"] = [f.get("law_domain")]
        seen[key] = f
        out.append(f)
    return out


def merge_runs(runs: List[DomainRun], reg: DomainRegistry, jurisdiction: str) -> Dict[str, Any]:
    """What check_compliance gets from the domains: one law context (the
    kept domains' articles, for the policy agents' citations and the Law
    tab), the rule findings, the legal findings and reports, and a failed
    check per failed domain. Failed domains give nothing else."""
    kept = [r for r in runs if r.status == "done"]
    laws = [r.law for r in runs if r.law is not None]
    first = laws[0] if laws else None
    merged = LawContext(
        jurisdiction=first.jurisdiction if first else jurisdiction,
        coverage=first.coverage if first else "assumed",
        not_covered_law=first.not_covered_law if first else None,
        coverage_reason=first.coverage_reason if first else None,
    )
    by_id: Dict[str, LawArticleContext] = {}
    for r in kept:
        for a in r.law.articles:
            have = by_id.get(a.article_id)
            if have is None:
                by_id[a.article_id] = a
            else:
                have.clause_ids = list(dict.fromkeys(have.clause_ids + a.clause_ids))
        merged.checklist += r.law.checklist
        merged.limits += r.law.limits
        merged.dropped_repealed += r.law.dropped_repealed
    merged.articles = list(by_id.values())
    if not any(r.law and not r.law.skipped for r in kept):
        # No domain had law to check: the first reason says why (no law
        # imported, retrieval off, not covered…).
        reasons = [r.law.skipped for r in runs if r.law and r.law.skipped]
        merged.skipped = reasons[0] if reasons else None
        merged.failed = any(r.law and r.law.failed for r in runs) and not kept

    failed_checks: List[str] = []
    for r in runs:
        if r.status == "failed":
            failed_checks.append(f"{domain_name(r.slug, reg)}: {r.error or 'failed'}")
        elif r.status == "done":
            failed_checks += [f"{domain_name(r.slug, reg)} — {m}" for m in r.failed_checks]

    def combined(key: str) -> Dict[str, Any]:
        reports = {r.slug: getattr(r, key) for r in kept if getattr(r, key)}
        statuses = [rep.get("status") for rep in reports.values()]
        status = ("done" if "done" in statuses else "partial" if "partial" in statuses else "skipped") if statuses else "skipped"
        if "partial" in statuses or (status == "done" and any(s == "failed" for s in statuses)):
            status = "partial"
        out: Dict[str, Any] = {"status": status, "domains": reports}
        if key == "reasoning":
            out["suppletive_downgraded"] = sum(int(rep.get("suppletive_downgraded") or 0) for rep in reports.values())
        if status == "skipped":
            reasons = [rep.get("reason") for rep in reports.values() if rep.get("reason")]
            out["reason"] = reasons[0] if reasons else "no law domain was checked"
        return out

    return {
        "law": merged,
        "rule_findings": _distinct(f for r in kept for f in r.rule_findings),
        "legal": {
            "findings": _distinct(f for r in kept for f in r.legal_findings),
            "reasoning": combined("reasoning"),
            "checklist": combined("checklist"),
            "failed_checks": failed_checks,
        },
    }


def rescore_with_domain(contract: Any, run: DomainRun, reg: DomainRegistry, snapshot: List[Dict[str, Any]]) -> Dict[str, Any]:
    """The contract fields after re-running one domain: its findings and
    failed checks swapped for the new run's (a failed run adds none, as in
    the full check), its citations verified against its own law, and the
    score and recommendation recomputed from the findings as check_compliance
    does (a law finding or a failed check never leaves APPROVE)."""
    from app.services.compliance_check import ComplianceFinding
    from app.services.compliance_score import count_severities, recommend, score_findings
    from app.services.law_citations import validate_citations
    from app.services.round_reconciliation import fingerprint

    name = domain_name(run.slug, reg)
    new: List[Dict[str, Any]] = []
    failed_new: List[str] = []
    if run.status == "done":
        objs = []
        for data in run.findings:
            try:
                objs.append(ComplianceFinding(**data))
            except Exception as e:  # noqa: BLE001
                failed_new.append(f"{name} — invalid finding ({type(e).__name__})")
        legal = [o for o in objs if o.source.value != "rule_engine"]
        validate_citations(legal, run.law)
        for o in objs:
            if o.source.value != "rule_engine" and o.uncited:
                continue  # a legal finding is its citation (as in check_compliance)
            d = o.model_dump(mode="json")
            d["fingerprint"] = fingerprint(d, snapshot)
            new.append(d)
        failed_new += [f"{name} — {m}" for m in run.failed_checks]
    elif run.status == "failed":
        failed_new.append(f"{name}: {run.error or 'failed'}")

    # Cross-domain risks (#52) come from facts, not from this domain's run.
    risks = [r for r in (contract.risks or [])
             if r.get("law_domain") != run.slug or r.get("source") == "cross_domain_rule"] + new
    failed = [f for f in (contract.failed_checks or [])
              if not (isinstance(f, str) and (f.startswith(f"{name}: ") or f.startswith(f"{name} — ")))] + failed_new

    objs = []
    for r in risks:
        try:
            objs.append(ComplianceFinding(**r))
        except Exception:  # noqa: BLE001 - a stored finding from an older shape still counts by severity below
            continue
    counts = count_severities(objs)
    score = score_findings(objs)
    law_count = sum(1 for o in objs if o.source.value in LAW_SOURCES and not o.uncited)
    recommendation = recommend(score, counts, failed_checks=len(failed), rule_findings=law_count)
    law_check = dict(contract.law_check or {})
    if law_check.get("coverage") in ("partial", "not_covered") or (not contract.policy_ids and law_check.get("skipped")):
        recommendation = "REVIEW_REQUIRED"
    domains = {**(contract.law_domains or {}), run.slug: run.record()}
    law_check["domains"] = domains
    # The domain's new reasoning report (its allowed departures feed the
    # aggregator's arbitration, #51).
    reasoning = dict(law_check.get("reasoning") or {})
    reasoning["domains"] = {**(reasoning.get("domains") or {}), run.slug: run.reasoning}
    law_check["reasoning"] = reasoning
    return {
        "risks": risks,
        "failed_checks": failed,
        "compliance_score": score,
        "recommendation": recommendation,
        "law_domains": domains,
        "law_check": law_check,
    }

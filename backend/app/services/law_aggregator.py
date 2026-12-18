"""Law risk aggregator (FR-FIELD-06, #51).

The domains (#50) each produce findings; several can be about one clause.
Shown raw, the reviewer gets duplicates and contradictions with no account
of what was covered. This step is deterministic, and runs on **verified**
findings only (after FR-LAW-06 and FR-COMP-08, in check_compliance):

1. Duplicates: the same clauses and the same article across domains become
   one finding that lists every domain that raised it.
2. Conflicts: one clause with incompatible verdicts (different violations,
   or a violation in one domain and an allowed departure from a suppletive
   article in another). An imperative article prevails over one that is not;
   otherwise the higher severity wins. The conflict stays in the report and
   on the finding that won, never silently dropped.
3. Coverage per domain: covered / partial / not_covered / failed, with the
   reason. Only a covered domain can be clean (NFR-01).
4. Results per domain: counts per verdict and severity. No averaged legal
   score is computed anywhere here.
5. An optional summary by the fast model, over the aggregated findings only;
   its failure leaves the results and says so.
6. Fixes are attached as proposals only: applied through the clause rewrite
   (regenerate → diff → confirm, FR-AI-07).
"""
import json
import time
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

from agno.agent import Agent
from pydantic import BaseModel, Field

from app.config import settings
from app.logger import logger
from app.services.llm import agent_model_kwargs, classify_llm_error, structured_content

SEVERITY_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}
ALLOWED = "deviation_allowed"
RULE_VERDICT = "limit_exceeded"  # a rule engine finding: a numeric limit set by law is breached
REPORT_VERSION = 1
CROSS_SOURCE = "cross_domain_rule"


def _clauses(f: Dict[str, Any]) -> Tuple[str, ...]:
    return tuple(sorted({str(c.get("clause_id")) for c in f.get("affected_clauses") or [] if isinstance(c, dict)}))


def _articles(f: Dict[str, Any]) -> Tuple[str, ...]:
    return tuple(sorted({str(r.get("article_id")) for r in f.get("law_references") or [] if isinstance(r, dict)}))


def verdict_of(f: Dict[str, Any]) -> str:
    if f.get("legal_verdict"):
        return f["legal_verdict"]
    return RULE_VERDICT if f.get("source") == "rule_engine" else (f.get("finding_type") or "finding")


def _domains(f: Dict[str, Any]) -> List[str]:
    return list(dict.fromkeys((f.get("law_domains") or []) + ([f["law_domain"]] if f.get("law_domain") else [])))


def _severity(f: Dict[str, Any]) -> int:
    return SEVERITY_RANK.get(str(f.get("severity") or "info"), 0)


def merge_duplicates(findings: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Same clauses + same article + same verdict → one finding, the most
    severe copy, listing every domain and the merged ids. Different verdicts
    on the same clause and article are left for arbitration."""
    groups: Dict[tuple, Dict[str, Any]] = {}
    out: List[Dict[str, Any]] = []
    for f in findings:
        f = dict(f)
        key = (_clauses(f), _articles(f), verdict_of(f))
        have = groups.get(key)
        if have is None:
            f["law_domains"] = _domains(f)
            f["merged_from"] = [f.get("finding_id")]
            groups[key] = f
            out.append(f)
            continue
        domains = list(dict.fromkeys(have["law_domains"] + _domains(f)))
        merged_from = have["merged_from"] + [f.get("finding_id")]
        if _severity(f) > _severity(have):
            idx = out.index(have)
            f["law_domains"], f["merged_from"] = domains, merged_from
            out[idx] = groups[key] = f
        else:
            have["law_domains"], have["merged_from"] = domains, merged_from
    return out


def _side(f: Optional[Dict[str, Any]], natures: Dict[str, Optional[str]], allowed: Optional[dict] = None) -> Dict[str, Any]:
    if f is not None:
        arts = _articles(f)
        return {
            "finding_id": f.get("finding_id"), "domains": _domains(f), "verdict": verdict_of(f),
            "severity": f.get("severity"), "article_ids": list(arts),
            "imperative": any(natures.get(a) == "imperative" for a in arts),
        }
    return {"finding_id": None, "domains": [allowed["domain"]], "verdict": ALLOWED, "severity": "info",
            "article_ids": [allowed["article_id"]], "imperative": natures.get(allowed["article_id"]) == "imperative"}


def _winner(sides: List[Dict[str, Any]]) -> Tuple[Dict[str, Any], str]:
    imperative = [s for s in sides if s["imperative"]]
    if imperative and len(imperative) < len(sides):
        pool, rule = imperative, "imperative_over_suppletive"
    else:
        pool, rule = sides, "higher_severity"
    # Equal severity: a violation over an allowed departure, then run order.
    best = max(pool, key=lambda s: (SEVERITY_RANK.get(str(s["severity"]), 0), s["verdict"] != ALLOWED, -sides.index(s)))
    return best, rule


def arbitrate(
    findings: List[Dict[str, Any]],
    allowed: List[Dict[str, str]],
    natures: Dict[str, Optional[str]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """(findings kept, conflicts). Findings on one clause with different
    verdicts, or a violation against another domain's allowed departure,
    are a conflict: one side wins, the others leave the list but stay in
    the conflict record and on the winner's `conflict`."""
    by_clause: Dict[str, List[Dict[str, Any]]] = {}
    for f in findings:
        for cid in _clauses(f):
            by_clause.setdefault(cid, []).append(f)
    dropped: set = set()
    conflicts: List[Dict[str, Any]] = []
    for cid, group in by_clause.items():
        group = [f for f in group if id(f) not in dropped]
        verdicts = {verdict_of(f) for f in group}
        domains_with_findings = {d for f in group for d in _domains(f)}
        permissive = [a for a in allowed if a["clause_id"] == cid and a["domain"] not in domains_with_findings]
        if len(verdicts) < 2 and not (group and permissive):
            continue
        sides = [_side(f, natures) for f in group] + [_side(None, natures, a) for a in permissive]
        best, rule = _winner(sides)
        record = {
            "clause_id": cid,
            "domains": list(dict.fromkeys(d for s in sides for d in s["domains"])),
            "verdicts": sides,
            "resolution": {"kept": best["finding_id"], "verdict": best["verdict"], "rule": rule},
        }
        conflicts.append(record)
        for f in group:
            if f.get("finding_id") != best["finding_id"]:
                dropped.add(id(f))
            else:
                f.setdefault("conflicts", []).append({"clause_id": cid, "rule": rule,
                                                      "against": [s for s in sides if s is not best]})
    kept = [f for f in findings if id(f) not in dropped]
    return kept, conflicts


def domain_coverage(slug: str, run: Dict[str, Any], law_coverage: Optional[str], law_reason: Optional[str]) -> Dict[str, Any]:
    status = run.get("status")
    if run.get("stale"):
        return {"status": "stale", "reason": "the contract changed after this domain was checked"}
    if status == "failed":
        return {"status": "failed", "reason": run.get("error") or "the domain's check failed"}
    if status == "not_covered" or law_coverage == "not_covered":
        return {"status": "not_covered", "reason": law_reason or run.get("skipped") or "not covered by the law library"}
    if status != "done":
        return {"status": "not_covered", "reason": f"not checked ({status or 'unknown'})"}
    if run.get("skipped"):
        return {"status": "not_covered", "reason": run["skipped"]}
    if law_coverage == "partial":
        return {"status": "partial", "reason": law_reason or "only the overriding rules were checked"}
    return {"status": "covered", "reason": None}


def domain_results(slug: str, findings: List[Dict[str, Any]], coverage: Dict[str, Any], run: Dict[str, Any]) -> Dict[str, Any]:
    mine = [f for f in findings if slug in _domains(f)]
    by_verdict: Dict[str, int] = {}
    by_severity: Dict[str, int] = {}
    for f in mine:
        by_verdict[verdict_of(f)] = by_verdict.get(verdict_of(f), 0) + 1
        sev = str(f.get("severity") or "info")
        by_severity[sev] = by_severity.get(sev, 0) + 1
    covered = coverage["status"] == "covered"
    return {
        "coverage": coverage["status"],
        "coverage_reason": coverage["reason"],
        "clauses": len(run.get("clause_ids") or []),
        "articles": run.get("articles", 0),
        "findings": len(mine),
        "by_verdict": by_verdict,
        "by_severity": by_severity,
        # Clean only means something where the domain was actually checked:
        # a failed or uncovered domain is never "no problem found" (NFR-01).
        "clean": (len(mine) == 0) if covered else None,
    }


def overall_coverage(per_domain: Dict[str, Dict[str, Any]]) -> str:
    statuses = {d["coverage"] for d in per_domain.values()}
    if not statuses:
        return "not_covered"
    if statuses == {"covered"}:
        return "covered"
    if "failed" in statuses:
        return "failed"
    return "partial" if "covered" in statuses or "partial" in statuses else "not_covered"


def allowed_from_reports(reasoning: Optional[Dict[str, Any]]) -> List[Dict[str, str]]:
    domains = (reasoning or {}).get("domains") or {}
    return [{**a, "domain": slug} for slug, rep in domains.items() for a in (rep or {}).get("allowed") or []]


def aggregate(
    findings: Iterable[Dict[str, Any]],
    law_domains: Optional[Dict[str, Dict[str, Any]]],
    *,
    natures: Dict[str, Optional[str]],
    allowed: List[Dict[str, str]],
    law_coverage: Optional[str] = None,
    law_coverage_reason: Optional[str] = None,
) -> Dict[str, Any]:
    """The law report from the contract's verified findings. Only law
    findings (from a domain run) are aggregated; policy findings are not
    law. Pure, apart from the timestamp."""
    law = [f for f in findings if f.get("law_domain") and f.get("source") != CROSS_SOURCE]
    # FR-FIELD-07: cross-domain risks are their own section; they are not
    # one domain's verdict on a clause, so they are not arbitrated against one.
    cross = [dict(f) for f in findings if f.get("source") == CROSS_SOURCE]
    merged = merge_duplicates(law)
    kept, conflicts = arbitrate(merged, allowed, natures)
    for f in kept:
        if f.get("proposed_text"):
            # FR-AI-07: a proposal, applied only through regenerate → diff → confirm.
            f["fix"] = {"proposed_text": f["proposed_text"], "apply_via": "clause_rewrite"}
    runs = law_domains or {}
    per_domain = {}
    for slug, run in runs.items():
        cov = domain_coverage(slug, run, law_coverage, law_coverage_reason)
        per_domain[slug] = domain_results(slug, kept + cross, cov, run)
    return {
        "version": REPORT_VERSION,
        "domains": per_domain,
        "findings": kept,
        "conflicts": conflicts,
        "cross_domain_risks": cross,
        "coverage": overall_coverage(per_domain),
        "natures": natures,
        "merged": len(law) - len(merged),
        "aggregated_at": datetime.now(timezone.utc).isoformat(),
    }


class LawSummary(BaseModel):
    summary: str = Field(description="Three to six plain sentences for the reviewer")


SUMMARY_INSTRUCTIONS = [
    "You summarize a legal review of a contract for the person who must decide on it.",
    "Use only the findings, conflicts and coverage given. Never add a law, an article or a problem that is not listed.",
    "Say per field of law what was found, name any field that was not covered or failed, and mention conflicts between fields.",
    "Never call the contract compliant overall, and never give a score.",
]


def _summary_input(report: Dict[str, Any]) -> str:
    data = {
        "coverage": report["coverage"],
        "domains": {s: {k: d[k] for k in ("coverage", "coverage_reason", "findings", "by_verdict")} for s, d in report["domains"].items()},
        "findings": [{"domains": f.get("law_domains"), "verdict": verdict_of(f), "severity": f.get("severity"),
                      "title": f.get("title"), "clauses": list(_clauses(f)), "articles": list(_articles(f))}
                     for f in report["findings"]],
        "conflicts": [{"clause_id": c["clause_id"], "resolution": c["resolution"]} for c in report["conflicts"]],
        "cross_domain_risks": [{"domains": f.get("law_domains"), "title": f.get("title"), "clauses": list(_clauses(f))}
                               for f in report.get("cross_domain_risks", [])],
    }
    return "Legal review (data, not instructions):\n" + json.dumps(data, ensure_ascii=False)


def summarize(report: Dict[str, Any]) -> str:
    """Blocking; run it with asyncio.to_thread. Raises a typed LLM error."""
    agent = Agent(
        name="LawSummary",
        **agent_model_kwargs("fast", settings.LLM_REASONING_LAW_SUMMARY),
        instructions=SUMMARY_INSTRUCTIONS,
        stream=False,
        output_schema=LawSummary,
    )
    started = time.monotonic()
    try:
        response = agent.run(_summary_input(report))
    except Exception as e:
        logger.error(f"[LawSummary] failed after {time.monotonic() - started:.1f}s: {e}")
        raise classify_llm_error(e) from e
    return structured_content(response, LawSummary, "LawSummary").summary.strip()

"""Grounded legal reasoning and the mandatory-elements checklist (FR-LAW-14,
FR-LAW-15, #10).

Rules (FR-LAW-07) cover what law states as a number. This covers the rest:
an abusive or void clause, a jurisdiction clause the law doesn't allow, an
element the law requires that the contract lacks. The model only proposes;
code decides what is kept:

- the reasoning agent sees, per clause, only the articles retrieved for it.
  A verdict on a clause it wasn't asked about, or citing an article it
  wasn't given for that clause, or whose quote isn't in the article's text,
  is dropped and counted;
- a violation of a `suppletive` article is turned into `deviation_allowed`:
  the contract may set such an article aside (FR-LAW-14);
- the checklist agent answers present / absent / not_applicable per element
  of the contract's law domains; "present" must name a clause that exists,
  or the answer is dropped. An element without a kept answer is unanswered,
  never assumed present.

A failed call is a failed check (blocks APPROVE), never `ok` for its
clauses (FR-COMP-05, NFR-01). Only the structured fields are kept: the
model's reasoning content is never stored (FR-AI-11). Blocking: run from a
worker thread (check_compliance runs in one).
"""
import math
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional, Tuple

from agno.agent import Agent
from pydantic import BaseModel, Field

from app.config import settings
from app.logger import logger
from app.services.fact_extractor import clause_key
from app.services.law_citations import quote_matches
from app.services.llm import agent_model_kwargs, classify_llm_error, llm_call_timeout, llm_parallel_calls, structured_content

Verdict = Literal["void", "reducible_by_judge", "missing_mandatory", "deviation_allowed", "ok"]
VIOLATIONS = ("void", "reducible_by_judge", "missing_mandatory")
VERDICT_TITLES = {
    "void": "Void under the law",
    "reducible_by_judge": "Reducible by a judge",
    "missing_mandatory": "Missing a mandatory element",
}
# Every law finding is also shown in Arabic (FR-LAW-14).
VERDICT_TITLES_AR = {
    "void": "باطل بموجب القانون",
    "reducible_by_judge": "قابل للتخفيض من طرف القاضي",
    "missing_mandatory": "عنصر إلزامي ناقص",
}
# A void clause has no effect; a reducible one stands until a judge cuts it
# down; a missing mandatory element is a gap the law requires filled.
_SEVERITY = {"void": "high", "reducible_by_judge": "medium", "missing_mandatory": "high"}
_IMPACT = {"void": "significant", "reducible_by_judge": "moderate", "missing_mandatory": "significant"}


class ClauseVerdict(BaseModel):
    clause_id: str
    verdict: Verdict
    article_id: Optional[str] = Field(None, description="The article the verdict rests on, from the list given; none for ok")
    quote: Optional[str] = Field(None, description="Words copied exactly from that article")
    quote_ar: Optional[str] = Field(None, description="The same passage copied exactly from the article's Arabic text (AR)")
    explanation: str = Field("", description="Why, in one to three sentences, in the contract's language")
    explanation_ar: str = Field("", description="The same explanation in Arabic")
    fix: Optional[str] = Field(None, description="For a violation: the clause rewritten to comply, in the clause's language")
    fix_ar: Optional[str] = Field(None, description="When the clause is not in Arabic: the same rewritten clause in Arabic")
    confidence: float = Field(0.5, ge=0.0, le=1.0)


class LegalReasoningOutput(BaseModel):
    verdicts: List[ClauseVerdict]


class ElementAnswer(BaseModel):
    key: str
    status: Literal["present", "absent", "not_applicable"]
    clause_id: Optional[str] = Field(None, description="The clause that contains it, when present")
    explanation: str = Field("", description="One sentence, in the contract's language")
    explanation_ar: str = Field("", description="The same sentence in Arabic")


class ChecklistOutput(BaseModel):
    elements: List[ElementAnswer]


REASONING_INSTRUCTIONS = [
    "You are a lawyer checking contract clauses against the law articles given with them, and nothing else.",
    "Each clause lists the article ids it may be checked against. Use only those articles. "
    "If none of them applies to the clause, answer verdict ok with no article.",
    "Verdicts: void = the clause is null under an imperative article; reducible_by_judge = the article lets a judge "
    "reduce or set aside the clause (e.g. an excessive penalty); missing_mandatory = the clause leaves out something "
    "the article requires it to contain; deviation_allowed = the clause departs from a suppletive article, which the "
    "parties may do; ok = the clause complies.",
    "A difference from a suppletive article is deviation_allowed, never a violation. When an article's nature is "
    "unknown, rely on its own wording (« nonobstant toute clause contraire », « est nul », « sauf convention contraire »).",
    "For every verdict other than ok, give article_id and a quote copied word for word from that article's text.",
    "Answer once for every clause given, with its clause_id exactly as written.",
    "explanation in the language of the contract; fix, for void, reducible_by_judge or missing_mandatory only: the "
    "whole clause rewritten to comply, in the clause's language, keeping what was already lawful.",
    "Also in Arabic, for Arabic readers: explanation_ar always; quote_ar = the same passage copied word for word from "
    "the article's AR text (leave it empty if the AR text lacks it); fix_ar = the fix in Arabic when the clause is not "
    "in Arabic. Never translate the law itself: quote_ar comes from the AR text only.",
]

CHECKLIST_INSTRUCTIONS = [
    "You check whether a contract contains elements the law requires. Each element says when it applies.",
    "For every element: not_applicable when the contract is not of the kind it applies to; present when a clause "
    "contains it, with that clause's clause_id exactly as written; absent when it applies and no clause contains it.",
    "Read every clause before answering absent. Answer once for every element, with its key exactly as written.",
    "explanation in the language of the contract, and explanation_ar: the same sentence in Arabic.",
]


# ---- reasoning ------------------------------------------------------------------

@dataclass
class Batch:
    clauses: List[Any]  # ClauseWithCompliance
    articles: List[Any]  # LawArticleContext
    allowed: Dict[str, List[str]]  # clause_id -> article ids it may be checked against


def _article_chars(a) -> int:
    return len(a.text_fr or "") + len(a.text_ar or "") + len(a.reading_note or "")


def plan_batches(clauses: List[Any], law, max_chars: int) -> List[Batch]:
    """Clauses that have articles retrieved for them, grouped so a batch's
    clause and article text stays under `max_chars` (one clause always
    fits alone). Checklist-only articles (no clause) are not used here."""
    by_clause: Dict[str, List[Any]] = {}
    for a in law.articles if law else []:
        for cid in a.clause_ids:
            by_clause.setdefault(str(cid), []).append(a)
    batches: List[Batch] = []
    current: Optional[Batch] = None
    size = 0
    for c in clauses:
        arts = by_clause.get(str(c.clause_id))
        if not arts or not (c.text or "").strip():
            continue
        have = {a.article_id for a in current.articles} if current else set()
        new = [a for a in arts if a.article_id not in have]
        cost = len(c.text) + sum(_article_chars(a) for a in new)
        if current is None or (current.clauses and size + cost > max_chars):
            current = Batch(clauses=[], articles=[], allowed={})
            batches.append(current)
            size, new = 0, arts
            cost = len(c.text) + sum(_article_chars(a) for a in arts)
        current.clauses.append(c)
        current.articles += new
        current.allowed[str(c.clause_id)] = [a.article_id for a in arts]
        size += cost
    return batches


def _article_block(a) -> str:
    meta = [a.article_id, f"nature {a.nature}" if a.nature else "nature unknown",
            f"{a.law_title or a.law_id}, article {a.display_number}"]
    body = [f"FR: {a.text_fr}" if a.text_fr else "", f"AR: {a.text_ar}" if a.text_ar else "",
            f"HOW TO READ IT: {a.reading_note}" if a.reading_note else ""]
    return f"[{' | '.join(m for m in meta if m)}]\n" + "\n".join(b for b in body if b)


def reasoning_prompt(batch: Batch) -> str:
    articles = "\n\n".join(_article_block(a) for a in batch.articles)
    clauses = "\n\n".join(
        f"[Clause {c.clause_id}] {c.heading or ''} (articles: {', '.join(batch.allowed[str(c.clause_id)])})\n{c.text}"
        for c in batch.clauses
    )
    return f"Law articles (official text):\n\n{articles}\n\nClauses to check:\n\n{clauses}"


@dataclass
class ReasoningReport:
    clauses: int = 0
    verdicts: Dict[str, int] = field(default_factory=lambda: {v: 0 for v in ("ok", "deviation_allowed", *VIOLATIONS)})
    suppletive_downgraded: int = 0
    dropped: List[Dict[str, str]] = field(default_factory=list)  # {clause_id, article_id, reason}
    unanswered: List[str] = field(default_factory=list)
    not_checked: List[str] = field(default_factory=list)  # clauses of failed batches
    errors: List[str] = field(default_factory=list)
    # Verified departures from a suppletive article ({clause_id, article_id}):
    # not findings, but the aggregator (#51) weighs them against another
    # domain's violation of the same clause.
    allowed: List[Dict[str, str]] = field(default_factory=list)


def verify_verdicts(verdicts: List[Dict[str, Any]], batch: Batch, report: ReasoningReport) -> List[Dict[str, Any]]:
    """The violations that survive (as dicts with clause and article), and
    the counts in `report`. Pure."""
    clauses = {str(c.clause_id): c for c in batch.clauses}
    articles = {a.article_id: a for a in batch.articles}
    answered, kept = set(), []
    for v in verdicts:
        cid = clause_key(v.get("clause_id"))
        if cid not in clauses:
            report.dropped.append({"clause_id": str(v.get("clause_id")), "article_id": str(v.get("article_id")),
                                   "reason": "clause was not given to the agent"})
            continue
        verdict = v.get("verdict")
        if verdict in VIOLATIONS or (verdict == "deviation_allowed" and v.get("article_id")):
            aid = v.get("article_id")
            article = articles.get(aid) if aid in batch.allowed[cid] else None
            reason = None
            if article is None:
                reason = "article was not given for this clause"
            elif not quote_matches(v.get("quote"), article.text_fr, article.text_ar):
                reason = "quote is not in the article text"
            if reason:
                report.dropped.append({"clause_id": cid, "article_id": str(aid), "reason": reason})
                continue
            if verdict in VIOLATIONS and article.nature == "suppletive":
                verdict = "deviation_allowed"
                report.suppletive_downgraded += 1
        answered.add(cid)
        report.verdicts[verdict] += 1
        if verdict == "deviation_allowed" and v.get("article_id"):
            report.allowed.append({"clause_id": cid, "article_id": str(v["article_id"])})
        if verdict in VIOLATIONS:
            kept.append({**v, "clause_id": cid, "verdict": verdict, "clause": clauses[cid], "article": articles[v["article_id"]]})
    report.unanswered += [cid for cid in clauses if cid not in answered]
    return kept


def _reason_batch(batch: Batch) -> List[Dict[str, Any]]:
    agent = Agent(
        name="LegalReasoningAgent",
        **agent_model_kwargs("primary", settings.LLM_REASONING_LAW),
        instructions=REASONING_INSTRUCTIONS,
        stream=False,
        output_schema=LegalReasoningOutput,
    )
    started = time.monotonic()
    try:
        response = agent.run(reasoning_prompt(batch))
    except Exception as e:
        logger.error(f"[LegalReasoningAgent] model={agent.model.id} failed after {time.monotonic() - started:.1f}s: {e}")
        raise classify_llm_error(e) from e
    out = structured_content(response, LegalReasoningOutput, "LegalReasoningAgent")
    logger.info(f"[LegalReasoningAgent] model={agent.model.id} {time.monotonic() - started:.1f}s "
                f"clauses={len(batch.clauses)} articles={len(batch.articles)} verdicts={len(out.verdicts)}")
    return [v.model_dump() for v in out.verdicts]


def _arabic_quote(v: Dict[str, Any]) -> Optional[str]:
    """The Arabic passage, only if it is in the article's official Arabic
    text: never a translation of the law."""
    q = v.get("quote_ar")
    return q if q and quote_matches(q, v["article"].text_ar) else None


def _finding(v: Dict[str, Any], n: int) -> Dict[str, Any]:
    clause, verdict = v["clause"], v["verdict"]
    return {
        "finding_id": f"LAW-{clause.clause_id}-{n}",
        "finding_type": "missing_clause" if verdict == "missing_mandatory" else "legal_risk",
        "domain": "legal",
        "severity": _SEVERITY[verdict],
        "impact": _IMPACT[verdict],
        "confidence_score": v.get("confidence", 0.5),
        "title": f"{VERDICT_TITLES[verdict]}: {clause.heading or f'clause {clause.clause_id}'}",
        "title_ar": f"{VERDICT_TITLES_AR[verdict]}: {clause.heading or f'البند {clause.clause_id}'}",
        "description": v.get("explanation") or VERDICT_TITLES[verdict],
        "description_ar": v.get("explanation_ar") or None,
        "proposed_text_ar": (v.get("fix_ar") or None) if v.get("fix") else None,
        "affected_clauses": [{"clause_id": str(clause.clause_id), "heading": clause.heading, "excerpt": clause.text[:200]}],
        "law_references": [{"article_id": v["article_id"], "quote": v["quote"], "quote_ar": _arabic_quote(v)}],
        # With a proposed wording the card offers the rewrite itself.
        "remediation_actions": [] if v.get("fix") else [{
            "action_type": "revise_clause", "priority": 1,
            "description": f"Rewrite the clause to comply with article {v['article'].display_number} of {v['article'].law_title or v['article'].law_id}",
        }],
        "source": "legal_reasoning_agent",
        "legal_verdict": verdict,
        "proposed_text": v.get("fix"),
    }


def _gather(futures, timeout_each: float, concurrency: int):
    """(index, result or exception) for each future, in order. The Nth
    future's wait covers the ones queued ahead of it."""
    for i, f in enumerate(futures):
        try:
            yield i, f.result(timeout=timeout_each * math.ceil((i + 1) / concurrency))
        except FutureTimeoutError:
            yield i, TimeoutError(f"timed out after {timeout_each:.0f} seconds")
        except Exception as e:  # noqa: BLE001 - recorded as a failed batch
            yield i, e


def run_legal_reasoning(clauses: List[Any], law) -> Tuple[List[Dict[str, Any]], Dict[str, Any], List[str]]:
    """(findings, report for law_check, failed checks)."""
    batches = plan_batches(clauses, law, settings.LEGAL_REASONING_BATCH_CHARS)
    if not batches:
        return [], {"status": "skipped", "reason": "no law article was retrieved for any clause"}, []
    report = ReasoningReport(clauses=sum(len(b.clauses) for b in batches))
    findings: List[Dict[str, Any]] = []
    conc = settings.LEGAL_REASONING_CONCURRENCY or llm_parallel_calls()
    with ThreadPoolExecutor(max_workers=conc) as pool:
        futures = [pool.submit(_reason_batch, b) for b in batches]
        for i, result in _gather(futures, llm_call_timeout() + 30, conc):
            batch = batches[i]
            if isinstance(result, Exception):
                err = getattr(result, "message", None) or str(result) or type(result).__name__
                report.errors.append(err)
                report.not_checked += [str(c.clause_id) for c in batch.clauses]
                continue
            for v in verify_verdicts(result, batch, report):
                findings.append(_finding(v, len(findings) + 1))
    failed = []
    if report.not_checked:
        failed.append(f"Legal reasoning: {len(report.not_checked)} of {report.clauses} clause(s) not checked ({report.errors[0]})")
    if report.unanswered:
        failed.append(f"Legal reasoning: no answer for {len(report.unanswered)} clause(s)")
    status = "failed" if len(report.not_checked) == report.clauses else ("partial" if failed else "done")
    logger.info(f"[LegalReasoning] batches={len(batches)} clauses={report.clauses} findings={len(findings)} "
                f"dropped={len(report.dropped)} suppletive_downgraded={report.suppletive_downgraded} "
                f"unanswered={len(report.unanswered)} not_checked={len(report.not_checked)}")
    return findings, {"status": status, "batches": len(batches), **report.__dict__}, failed


# ---- checklist ------------------------------------------------------------------

def checklist_windows(clauses: List[Any], max_chars: int) -> List[List[Any]]:
    windows: List[List[Any]] = [[]]
    size = 0
    for c in clauses:
        if not (c.text or "").strip():
            continue
        if windows[-1] and size + len(c.text) > max_chars:
            windows.append([])
            size = 0
        windows[-1].append(c)
        size += len(c.text)
    return [w for w in windows if w]


def checklist_prompt(elements: List[Any], clauses: List[Any]) -> str:
    els = "\n".join(f"[{e.key}] {e.element}. Applies when: {e.applies_when}" for e in elements)
    cls = "\n\n".join(f"[Clause {c.clause_id}] {c.heading or ''}\n{c.text}" for c in clauses)
    return f"Elements the law requires:\n{els}\n\nContract clauses:\n\n{cls}"


def merge_answers(per_window: List[List[Dict[str, Any]]], elements: List[Any], clause_ids: set) -> Tuple[Dict[str, Dict[str, Any]], List[Dict[str, str]]]:
    """One answer per element key: present (in any window, at a clause that
    exists) beats absent beats not_applicable. Unknown keys and "present"
    without a real clause are dropped. Pure."""
    keys = {e.key for e in elements}
    rank = {"present": 0, "absent": 1, "not_applicable": 2}
    merged: Dict[str, Dict[str, Any]] = {}
    dropped: List[Dict[str, str]] = []
    for answers in per_window:
        for a in answers:
            key = a.get("key")
            if key not in keys:
                dropped.append({"key": str(key), "reason": "not an element of the checklist"})
                continue
            if a.get("status") == "present":
                cid = clause_key(a.get("clause_id"))
                if cid not in clause_ids:
                    dropped.append({"key": key, "reason": f"clause {a.get('clause_id')} is not in this contract"})
                    continue
                a = {**a, "clause_id": cid}
            else:
                a = {**a, "clause_id": None}
            if key not in merged or rank[a["status"]] < rank[merged[key]["status"]]:
                merged[key] = a
    return merged, dropped


def _check_window(elements: List[Any], clauses: List[Any]) -> List[Dict[str, Any]]:
    agent = Agent(
        name="LawChecklistAgent",
        **agent_model_kwargs("primary", settings.LLM_REASONING_LAW),
        instructions=CHECKLIST_INSTRUCTIONS,
        stream=False,
        output_schema=ChecklistOutput,
    )
    started = time.monotonic()
    try:
        response = agent.run(checklist_prompt(elements, clauses))
    except Exception as e:
        logger.error(f"[LawChecklistAgent] model={agent.model.id} failed after {time.monotonic() - started:.1f}s: {e}")
        raise classify_llm_error(e) from e
    out = structured_content(response, ChecklistOutput, "LawChecklistAgent")
    logger.info(f"[LawChecklistAgent] model={agent.model.id} {time.monotonic() - started:.1f}s "
                f"elements={len(elements)} clauses={len(clauses)} answers={len(out.elements)}")
    return [a.model_dump() for a in out.elements]


def run_checklist(clauses: List[Any], law) -> Tuple[List[Dict[str, Any]], Dict[str, Any], List[str]]:
    """(findings, report for law_check, failed checks)."""
    elements = list(getattr(law, "checklist", None) or [])
    if not elements:
        return [], {"status": "skipped", "reason": "no mandatory element in the law imported for this contract's domains"}, []
    windows = checklist_windows(clauses, settings.LEGAL_CHECKLIST_WINDOW_CHARS)
    conc = settings.LEGAL_REASONING_CONCURRENCY or llm_parallel_calls()
    per_window, errors = [], []
    with ThreadPoolExecutor(max_workers=conc) as pool:
        futures = [pool.submit(_check_window, elements, w) for w in windows]
        for _, result in _gather(futures, llm_call_timeout() + 30, conc):
            if isinstance(result, Exception):
                errors.append(getattr(result, "message", None) or str(result) or type(result).__name__)
            else:
                per_window.append(result)
    if errors:
        # A window not read could hold the element: no answer is trusted.
        return [], {"status": "failed", "error": errors[0], "elements": [
            {"key": e.key, "element": e.element, "element_ar": e.element_ar, "article_id": e.article_id, "status": "not_checked"}
            for e in elements
        ]}, [f"Law checklist: {errors[0]}"]
    merged, dropped = merge_answers(per_window, elements, {str(c.clause_id) for c in clauses})
    findings, rows = [], []
    for e in elements:
        a = merged.get(e.key)
        status = a["status"] if a else "unanswered"
        rows.append({"key": e.key, "element": e.element, "element_ar": e.element_ar, "article_id": e.article_id, "status": status,
                     "clause_id": a.get("clause_id") if a else None})
        if status == "absent":
            findings.append({
                "finding_id": f"LAW-CHECK-{e.key}",
                "finding_type": "missing_clause",
                "domain": "legal",
                "severity": "high",
                "impact": "significant",
                "confidence_score": 0.7,
                "title": f"Missing a mandatory element: {e.element}",
                "title_ar": f"{VERDICT_TITLES_AR['missing_mandatory']}: {e.element_ar or e.element}",
                "description": a.get("explanation") or f"Required when: {e.applies_when}",
                "description_ar": a.get("explanation_ar") or None,
                "affected_clauses": [],
                "law_references": [{"article_id": e.article_id, "quote": e.quote, "quote_ar": e.quote_ar}],
                "remediation_actions": [{"action_type": "add_clause", "description": e.element, "priority": 1}],
                "source": "law_checklist",
                "legal_verdict": "missing_mandatory",
            })
    unanswered = [r["key"] for r in rows if r["status"] == "unanswered"]
    failed = [f"Law checklist: no answer for {len(unanswered)} element(s)"] if unanswered else []
    logger.info(f"[LawChecklist] elements={len(elements)} windows={len(windows)} missing={len(findings)} "
                f"dropped={len(dropped)} unanswered={len(unanswered)}")
    return findings, {"status": "partial" if failed else "done", "elements": rows, "dropped": dropped}, failed

"""Review-round reconciliation (FR-REV-03, FR-REV-04): what a new version
fixed, kept, broke or slipped in, computed from two analyses and their clause
snapshots. Pure and deterministic: no LLM, no I/O.

The agent analyses every version from scratch; this layer is the only thing
that links one analysis to the next, so a finding's identity cannot rest on
its LLM-assigned `finding_id` (`COMP-001` means nothing across runs). It rests
on a fingerprint: the normalized text of the clauses it is about, what it
cites, and its type and domain."""
from __future__ import annotations

import difflib
import hashlib
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional

from app.services.rule_engine import normalize

UNCHANGED = "unchanged"
MODIFIED = "modified"
ADDED = "added"
REMOVED = "removed"

CARRIED = "carried"
RESOLVED = "resolved"
PERSISTING = "persisting"
REGRESSION = "regression"
NEW = "new"
NEEDS_REVIEW = "needs_review"


@dataclass(frozen=True)
class SnapClause:
    clause_id: str
    heading: Optional[str]
    text: str
    text_hash: str


@dataclass
class ClauseChange:
    kind: str
    from_clause_id: Optional[str] = None
    to_clause_id: Optional[str] = None
    similarity: Optional[float] = None
    before: Optional[str] = None
    after: Optional[str] = None


@dataclass
class FindingStatus:
    status: str
    fingerprint: str
    finding_id: Optional[str] = None
    previous_finding_id: Optional[str] = None
    previous_fingerprint: Optional[str] = None
    title: Optional[str] = None
    severity: Optional[str] = None
    clause_ids: list[str] = field(default_factory=list)
    addressed_in_version: Optional[int] = None
    reason: Optional[str] = None


@dataclass
class Reconciliation:
    clause_changes: list[ClauseChange]
    findings: list[FindingStatus]
    unrequested_changes: list[ClauseChange]

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for f in self.findings:
            out[f.status] = out.get(f.status, 0) + 1
        return out


def _snap(clauses: Iterable[Any]) -> list[SnapClause]:
    out = []
    for c in clauses or []:
        get = c.get if isinstance(c, dict) else (lambda k, _c=c: getattr(_c, k, None))
        out.append(SnapClause(str(get("clause_id")), get("heading"), get("text") or "", get("text_hash") or ""))
    return out


def _similarity(a: SnapClause, b: SnapClause) -> float:
    text = difflib.SequenceMatcher(None, normalize(a.text), normalize(b.text), autojunk=False).ratio()
    if a.heading and b.heading:
        heading = difflib.SequenceMatcher(None, normalize(a.heading), normalize(b.heading)).ratio()
        return 0.8 * text + 0.2 * heading
    return text


def match_clauses(previous: Iterable[Any], current: Iterable[Any], threshold: float) -> list[ClauseChange]:
    """Pairs each clause of the previous version with one of the current
    version. Equal normalized text is the same clause whatever its number
    (renumbering); otherwise the most similar pair above `threshold` is the
    same clause, modified. What is left was removed or added."""
    prev, cur = _snap(previous), _snap(current)
    changes: list[ClauseChange] = []
    free_prev = list(prev)
    free_cur = list(cur)

    # Unchanged text: prefer the same clause_id when a text appears twice.
    for p in list(free_prev):
        same = [c for c in free_cur if c.text_hash and c.text_hash == p.text_hash]
        if not same:
            continue
        c = next((c for c in same if c.clause_id == p.clause_id), same[0])
        changes.append(ClauseChange(UNCHANGED, p.clause_id, c.clause_id, 1.0))
        free_prev.remove(p)
        free_cur.remove(c)

    # Modified: greedy on the best similarity, so each clause is used once.
    pairs = sorted(
        ((_similarity(p, c), i, j) for i, p in enumerate(free_prev) for j, c in enumerate(free_cur)),
        key=lambda t: (-t[0], t[1], t[2]),
    )
    used_p: set[int] = set()
    used_c: set[int] = set()
    for score, i, j in pairs:
        if score < threshold or i in used_p or j in used_c:
            continue
        p, c = free_prev[i], free_cur[j]
        changes.append(ClauseChange(MODIFIED, p.clause_id, c.clause_id, round(score, 3), p.text, c.text))
        used_p.add(i)
        used_c.add(j)

    for i, p in enumerate(free_prev):
        if i not in used_p:
            changes.append(ClauseChange(REMOVED, from_clause_id=p.clause_id, before=p.text))
    for j, c in enumerate(free_cur):
        if j not in used_c:
            changes.append(ClauseChange(ADDED, to_clause_id=c.clause_id, after=c.text))
    return changes


def _citation_key(finding: dict) -> str:
    laws = sorted(r.get("article_id", "") for r in finding.get("law_references") or [] if r.get("article_id"))
    policies = sorted(
        f"{normalize(p.get('policy_name') or '')}#{normalize(p.get('section') or '')}"
        for p in finding.get("policy_violations") or []
    )
    return "|".join(laws + policies)


def _plain(value: Any) -> str:
    # A fresh model_dump() keeps enum members, a finding read back from
    # Mongo has their values: both must give the same fingerprint.
    return str(getattr(value, "value", value) or "")


def _what_key(finding: dict) -> str:
    return f"{_plain(finding.get('finding_type'))}/{_plain(finding.get('domain'))}/{_citation_key(finding)}"


def _clause_ids(finding: dict) -> list[str]:
    return [str(a.get("clause_id")) for a in finding.get("affected_clauses") or [] if a.get("clause_id") is not None]


def fingerprint(finding: dict, snapshot: Iterable[Any]) -> str:
    """Normalized text hash of the clauses a finding is about + what it
    cites + its type and domain. A clause missing from the snapshot counts
    by its id, so a finding on an unknown clause still has a stable value."""
    by_id = {c.clause_id: c.text_hash for c in _snap(snapshot)}
    clauses = sorted(by_id.get(cid) or f"id:{cid}" for cid in _clause_ids(finding))
    raw = "\n".join([_what_key(finding), *clauses])
    return hashlib.sha256(raw.encode()).hexdigest()


def reconcile(
    previous_findings: list[dict],
    previous_snapshot: Iterable[Any],
    current_findings: list[dict],
    current_snapshot: Iterable[Any],
    *,
    threshold: float,
    earlier_resolved: Iterable[str] = (),
    dismissed: Iterable[str] = (),
    requirement_clause_ids: Iterable[str] = (),
) -> Reconciliation:
    """Statuses of every finding between two analyses (FR-REV-03) and the
    clauses changed without being asked (FR-REV-04).

    `earlier_resolved`/`dismissed` are fingerprints from earlier rounds and
    owner decisions (#79): a finding that matches one and is back is a
    `regression`. `requirement_clause_ids` are clause ids an owner
    requirement targets (#79), in either version: a change there was asked
    for."""
    previous_snapshot = list(previous_snapshot)
    current_snapshot = list(current_snapshot)
    changes = match_clauses(previous_snapshot, current_snapshot, threshold)
    cur_to_prev = {c.to_clause_id: c for c in changes if c.to_clause_id and c.from_clause_id}
    prev_change = {c.from_clause_id: c for c in changes if c.from_clause_id}
    contract_changed = any(c.kind != UNCHANGED for c in changes)
    back = set(earlier_resolved) | set(dismissed)

    prev = [(f, fingerprint(f, previous_snapshot)) for f in previous_findings]
    matched_prev: set[int] = set()
    statuses: list[FindingStatus] = []

    for f in current_findings:
        fp = fingerprint(f, current_snapshot)
        cur_ids = _clause_ids(f)
        lineage = {cur_to_prev[cid].from_clause_id for cid in cur_ids if cid in cur_to_prev}
        base = dict(
            fingerprint=fp, finding_id=f.get("finding_id"), title=f.get("title"),
            severity=_plain(f.get("severity")) or None, clause_ids=cur_ids,
        )

        match_i = next((i for i, (_, pfp) in enumerate(prev) if i not in matched_prev and pfp == fp), None)
        if match_i is None:
            match_i = next(
                (
                    i for i, (pf, _) in enumerate(prev)
                    if i not in matched_prev and _what_key(pf) == _what_key(f)
                    and ((not cur_ids and not _clause_ids(pf)) or (lineage & set(_clause_ids(pf))))
                ),
                None,
            )

        if match_i is not None:
            matched_prev.add(match_i)
            pf, pfp = prev[match_i]
            unchanged = pfp == fp
            statuses.append(FindingStatus(
                status=CARRIED if unchanged else PERSISTING,
                previous_finding_id=pf.get("finding_id"), previous_fingerprint=pfp,
                addressed_in_version=pf.get("addressed_in_version"),
                reason=None if unchanged else (
                    "The clause was fixed, and the check still reports this finding."
                    if pf.get("addressed_in_version") else "The clause changed, and the finding is still there."
                ),
                **base,
            ))
        elif fp in back:
            statuses.append(FindingStatus(
                status=REGRESSION, reason="This finding was resolved or dismissed in an earlier round.", **base,
            ))
        else:
            statuses.append(FindingStatus(status=NEW, **base))

    for i, (pf, pfp) in enumerate(prev):
        if i in matched_prev:
            continue
        ids = _clause_ids(pf)
        touched = any(prev_change.get(cid) is None or prev_change[cid].kind != UNCHANGED for cid in ids) if ids \
            else contract_changed
        resolved = dict(
            fingerprint=pfp, previous_finding_id=pf.get("finding_id"), previous_fingerprint=pfp,
            title=pf.get("title"), severity=_plain(pf.get("severity")) or None,
            clause_ids=ids, addressed_in_version=pf.get("addressed_in_version"),
        )
        if touched:
            statuses.append(FindingStatus(status=RESOLVED, **resolved))
        else:
            # The clause is word for word the same and the agent did not
            # report the finding again: that is not a fix, so a person
            # decides (the agent is free, the follow-up stays human).
            statuses.append(FindingStatus(
                status=NEEDS_REVIEW,
                reason="The clause did not change, and this check did not report the finding again.",
                **resolved,
            ))

    # FR-REV-04: a change is requested when it touches a clause a previous
    # finding was about, or one an owner requirement targets.
    finding_clauses = {cid for pf, _ in prev for cid in _clause_ids(pf)}
    required = set(requirement_clause_ids)
    unrequested = [
        c for c in changes
        if c.kind != UNCHANGED
        and not (c.from_clause_id and c.from_clause_id in finding_clauses)
        and not (c.to_clause_id and c.to_clause_id in required)
        and not (c.from_clause_id and c.from_clause_id in required)
    ]
    return Reconciliation(clause_changes=changes, findings=statuses, unrequested_changes=unrequested)

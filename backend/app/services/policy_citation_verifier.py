"""Policy citation verifier (FR-COMP-08): deterministic, no LLM.

The agents are told to cite the policies in the prompt's "Company Policies"
block by name and policy clause id. Nothing guaranteed they did: a finding
could name a policy that was never given, a clause of another policy, or a
contract clause that does not exist. This module keeps only what the check
was actually given, and marks a policy-scoped finding left with nothing to
stand on `sourced=False` ("AI observation, not grounded in your selected
policies")."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Tuple

from app.logger import logger
from app.services.fact_extractor import clause_key
from app.services.rule_engine import normalize

# The agents whose findings are meant to rest on the selected policies.
# Rule-engine and legal findings rest on law and are verified elsewhere.
POLICY_AGENT_SOURCES = {"compliance_agent", "tariff_agent"}

_ELISION = re.compile(r"\.{3,}|…|\[\.\.\.\]")
_LINE = re.compile(r"^\[Policy: (?P<name>.*?) \| (?P<clause>[^|\]]*?) \| [^|\]]*? - [^|\]]*?(?: \| [^\]]*)?\] (?P<title>[^:]*):", re.M)


@dataclass
class PolicyEntry:
    name: str
    clause_id: str
    title: str = ""


@dataclass
class CitationChecks:
    removed_policy: int = 0
    removed_clause: int = 0
    removed_excerpt: int = 0
    unsourced_findings: int = 0
    removals: List[Dict[str, str]] = field(default_factory=list)

    def as_dict(self) -> Dict[str, int]:
        return {
            "removed_policy": self.removed_policy,
            "removed_clause": self.removed_clause,
            "removed_excerpt": self.removed_excerpt,
            "unsourced_findings": self.unsourced_findings,
        }


def _key(name: Optional[str]) -> str:
    return " ".join((name or "").split()).casefold()


def entries_from_context(context: Any) -> List[PolicyEntry]:
    """The policy clauses a context gave the agents. `resolve_policy_context`
    attaches them (`PolicyContext.entries`); a plain string (older callers,
    tests) is read back from its own `[Policy: …]` lines."""
    entries = getattr(context, "entries", None)
    if entries is not None:
        return list(entries)
    return [PolicyEntry(m["name"], m["clause"].strip(), m["title"].strip()) for m in _LINE.finditer(context or "")]


def excerpt_in(excerpt: Optional[str], text: str) -> bool:
    """Every piece of the excerpt, split at its elisions ("…", added when it
    was shortened), occurs in the clause in order, after normalization."""
    pieces = [p.strip(" .,;:-") for p in (normalize(x) for x in _ELISION.split(excerpt or ""))]
    pieces = [p for p in pieces if p]
    if not pieces:
        return False
    norm, pos = normalize(text or ""), 0
    for piece in pieces:
        at = norm.find(piece, pos)
        if at < 0:
            return False
        pos = at + len(piece)
    return True


def _value(x: Any) -> str:
    return str(getattr(x, "value", x) or "")


def verify_policy_citations(
    findings: Iterable[Any],
    entries: List[PolicyEntry],
    contract_clauses: Iterable[Any],
    policy_scoped: bool,
) -> CitationChecks:
    """Edits the findings in place (ComplianceFinding objects) and returns
    the counts. Removals are logged with the finding id and the reason,
    never contract text."""
    by_name: Dict[str, Tuple[str, Dict[str, PolicyEntry]]] = {}
    for e in entries:
        name, clauses = by_name.setdefault(_key(e.name), (e.name, {}))
        clauses[str(e.clause_id)] = e
    texts = {
        str(c.get("clause_id") if isinstance(c, dict) else c.clause_id): (c.get("text") if isinstance(c, dict) else c.text) or ""
        for c in contract_clauses
    }
    checks = CitationChecks()

    def removed(finding: Any, kind: str, reason: str) -> None:
        checks.removals.append({"finding_id": finding.finding_id, "kind": kind, "reason": reason})
        logger.info(f"[PolicyCitationVerifier] finding={finding.finding_id} removed {kind}: {reason}")

    for f in findings:
        kept_refs = []
        for ref in f.policy_violations or []:
            known = by_name.get(_key(ref.policy_name))
            if known is None:
                checks.removed_policy += 1
                removed(f, "policy", "policy not given to the check")
                continue
            ref.policy_name = known[0]  # the library's own spelling
            cid = getattr(ref, "policy_clause_id", None)
            if cid:
                entry = known[1].get(str(cid).strip())
                if entry is None:
                    checks.removed_policy += 1
                    removed(f, "policy", f"policy clause {cid} not given for that policy")
                    continue
                ref.policy_clause_title = entry.title or None
            kept_refs.append(ref)
        f.policy_violations = kept_refs

        kept_clauses = []
        for ac in f.affected_clauses or []:
            cid = clause_key(ac.clause_id)
            if cid not in texts:
                checks.removed_clause += 1
                removed(f, "clause", f"clause {ac.clause_id} is not in the contract")
                continue
            ac.clause_id = cid
            if ac.excerpt and not excerpt_in(ac.excerpt, texts[cid]):
                ac.excerpt = None
                checks.removed_excerpt += 1
                removed(f, "excerpt", f"excerpt is not in clause {cid}")
            kept_clauses.append(ac)
        f.affected_clauses = kept_clauses

        if (
            policy_scoped
            and _value(f.source) in POLICY_AGENT_SOURCES
            and not f.policy_violations
            and not f.law_references
        ):
            f.sourced = False
            checks.unsourced_findings += 1
    return checks

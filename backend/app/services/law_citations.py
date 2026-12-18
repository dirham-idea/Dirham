"""Law citation check after the LLM (FR-LAW-06, #26).

A finding's law reference survives only if
- the article is one the agents were given (`LawContext`), retrieved for one
  of the finding's affected clauses or referenced by such an article (a
  finding with no affected clause, e.g. a missing clause, may cite any of
  them), and
- its quote is in the article's stored French or Arabic text, compared
  after normalization (case, accents, Arabic diacritics, apostrophes,
  whitespace). An elided quote ("A … B") must match piece by piece, in order.

Failing references are dropped and counted, never shown as real (NFR-01). A
finding that cited law and lost every reference is kept but marked
`uncited`, so the reader knows its legal basis was not verified.
"""
from dataclasses import dataclass, field
import re
from typing import Any, Dict, List, Optional

from app.services.rule_engine import normalize

MIN_QUOTE_CHARS = 12  # shorter "quotes" ("la loi") match anything


@dataclass
class CitationReport:
    checked: int = 0
    kept: int = 0
    dropped: List[Dict[str, str]] = field(default_factory=list)  # {finding_id, article_id, reason}
    uncited: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {"checked": self.checked, "kept": self.kept, "dropped": len(self.dropped),
                "dropped_details": self.dropped, "uncited": self.uncited}


def _squash(text: str) -> str:
    # Spacing never decides a match: the JO's PDF text has stray spaces
    # ("1.000. 000 DA") and line breaks that a faithful quote drops.
    return re.sub(r"\s+", "", text)


def quote_matches(quote: Optional[str], *texts: Optional[str]) -> bool:
    pieces = [normalize(p) for p in re.split(r"\.{3,}|…|\[\.\.\.\]", quote or "")]
    pieces = [p.strip(" .,;:-") for p in pieces if p.strip(" .,;:-")]
    if not pieces or sum(len(p) for p in pieces) < MIN_QUOTE_CHARS:
        return False
    pieces = [_squash(p) for p in pieces]
    for text in texts:
        norm, pos = _squash(normalize(text or "")), 0
        for piece in pieces:
            at = norm.find(piece, pos)
            if at < 0:
                break
            pos = at + len(piece)
        else:
            return True
    return False


def _reason(ref, finding, articles) -> Optional[str]:
    article = articles.get(ref.article_id)
    if article is None:
        return "article was not provided to the agents"
    clause_ids = {str(c.clause_id) for c in finding.affected_clauses}
    if clause_ids and article.clause_ids and not clause_ids & set(article.clause_ids):
        return "article was not retrieved for the affected clauses"
    if not quote_matches(ref.quote, article.text_fr, article.text_ar):
        return "quote is not in the article text"
    return None


def validate_citations(findings: List[Any], law) -> CitationReport:
    """Filter each finding's `law_references` in place (ComplianceFinding
    objects) and mark `uncited`. `law` is the check's LawContext, or None
    when no law was given (then every law reference is dropped)."""
    articles = {a.article_id: a for a in (law.articles if law else [])}
    report = CitationReport()
    for f in findings:
        if not f.law_references:
            continue
        kept = []
        for ref in f.law_references:
            report.checked += 1
            reason = _reason(ref, f, articles)
            if reason:
                report.dropped.append({"finding_id": f.finding_id, "article_id": ref.article_id, "reason": reason})
            else:
                # The Arabic passage, when given, must be in the official
                # Arabic text too; otherwise only it goes (never re-typed law).
                if getattr(ref, "quote_ar", None) and not quote_matches(ref.quote_ar, articles[ref.article_id].text_ar):
                    ref.quote_ar = None
                kept.append(ref)
        report.kept += len(kept)
        f.law_references = kept
        if not kept:
            f.uncited = True
            report.uncited.append(f.finding_id)
    return report

"""Clause segmentation that never re-types the contract (#45, FR-EXT-03).

The extraction agent used to return every clause's full `text`, so a long
contract could come back truncated, merged or paraphrased and still pass the
schema. Here a clause's text is always a slice of the source:

- `segment_by_numbering` finds the contract's own numbering (Article N,
  المادة, 1. / 1.1 / 1.1.1, Arabic-Indic digits, Roman numerals) line by
  line. A number is only a clause start if it continues the numbering seen
  so far, so a line that happens to begin with "24 months" stays body text.
- `spans_from_anchors` places clause starts an LLM proposed as quoted
  opening words, for documents with no usable numbering. An anchor that
  isn't in the source is an error, never a guess.
- `coverage` measures how much of the document the clauses hold.

Text before the first clause is kept as a "Preamble" clause (parties,
recitals), so nothing in the document is dropped by the split itself.
"""

import re
from dataclasses import dataclass
from typing import List, Optional, Sequence

from app.exceptions import LLMInvalidOutput

_DIGITS = "0-9٠-٩۰-۹"
_NUM = rf"[{_DIGITS}]{{1,3}}"
_TO_WESTERN = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

_AR_ORDINALS = {
    "الأولى": 1, "الاولى": 1, "الأول": 1, "الاول": 1, "الثانية": 2, "الثاني": 2, "الثالثة": 3, "الثالث": 3,
    "الرابعة": 4, "الرابع": 4, "الخامسة": 5, "الخامس": 5, "السادسة": 6, "السادس": 6,
    "السابعة": 7, "السابع": 7, "الثامنة": 8, "الثامن": 8, "التاسعة": 9, "التاسع": 9,
    "العاشرة": 10, "العاشر": 10,
}
_FR_FIRST = {"premier", "première", "premiere", "1er", "1ère", "1ere"}

_ARTICLE = re.compile(
    rf"^(?:article|art\.|clause|section|المادة|مادة|البند|بند)\s+"
    rf"(?P<num>{_NUM}(?:[.\-]{_NUM})*|[IVXLC]{{1,6}}|premi[eè]re?|1er|1[eè]re|\S+)"
    rf"\s*(?:[:.\-–—)]\s*)?(?P<rest>.*)$",
    re.IGNORECASE,
)
_DOTTED = re.compile(rf"^(?P<num>{_NUM}(?:\.{_NUM})*)(?:[.)]\s*|\s+)(?P<rest>\S.*)$")
_ROMAN = re.compile(r"^(?P<num>[IVXLC]{1,6})[.)]\s+(?P<rest>\S.*)$")
_ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


@dataclass
class Span:
    clause_id: str
    heading: Optional[str]
    level: int
    start: int
    end: int
    preamble: bool = False


def _roman(value: str) -> Optional[int]:
    total, prev = 0, 0
    for ch in reversed(value.upper()):
        n = _ROMAN_VALUES.get(ch)
        if n is None:
            return None
        total = total - n if n < prev else total + n
        prev = max(prev, n)
    return total or None


def _path(num: str) -> Optional[List[int]]:
    num = num.translate(_TO_WESTERN).strip().rstrip(".")
    if num.lower() in _FR_FIRST:
        return [1]
    if num in _AR_ORDINALS:
        return [_AR_ORDINALS[num]]
    if re.fullmatch(r"[0-9]{1,3}(?:[.\-][0-9]{1,3})*", num):
        return [int(p) for p in re.split(r"[.\-]", num)]
    roman = _roman(num) if re.fullmatch(r"[IVXLCivxlc]{1,6}", num) else None
    return [roman] if roman else None


def _continues(path: List[int], current: List[int]) -> bool:
    """True when `path` is the next number after `current`: its first
    child, or the next sibling at some depth."""
    if not current:
        return path == [1]
    if path == current + [1]:
        return True
    k = len(path) - 1
    return k < len(current) and path[:k] == current[:k] and path[k] == current[k] + 1


def _heading(rest: str, has_body: bool) -> Optional[str]:
    rest = rest.strip()
    if not rest:
        return None
    head, sep, _ = rest.partition(":")
    if sep and 0 < len(head.split()) <= 6:
        return head.strip()
    # A short line with no sentence ending is a title: either it has a body
    # under it, or it only heads the sub-clauses that follow ("1. Definitions").
    if len(rest) <= 80 and not rest.endswith((".", ";", ",")) and (has_body or len(rest.split()) <= 8):
        return rest
    return None


def _lines(text: str):
    pos = 0
    for line in text.splitlines(keepends=True):
        yield pos, line
        pos += len(line)


def segment_by_numbering(text: str) -> List[Span]:
    """Clause spans from the document's own numbering; [] if it has fewer
    than two numbered clauses (the caller then falls back to anchors)."""
    starts = []  # (offset, path, rest)
    current: List[int] = []
    for offset, line in _lines(text):
        stripped = line.strip()
        if not stripped:
            continue
        match = _ARTICLE.match(stripped) or _DOTTED.match(stripped) or _ROMAN.match(stripped)
        if not match:
            continue
        path = _path(match.group("num"))
        if path is None and match.re is _ARTICLE:
            path = [current[0] + 1] if current else [1]  # an ordinal we don't know
        if path is None or not _continues(path, current):
            continue
        current = path
        starts.append((offset + (len(line) - len(line.lstrip())), path, match.group("rest")))
    if len(starts) < 2:
        return []

    spans: List[Span] = []
    for i, (start, path, rest) in enumerate(starts):
        end = starts[i + 1][0] if i + 1 < len(starts) else len(text)
        has_body = "\n" in text[start:end].strip()
        spans.append(Span(".".join(map(str, path)), _heading(rest, has_body), len(path), start, end))
    return with_preamble(text, spans)


def _normalized(text: str):
    """Whitespace-collapsed text and, for each of its characters, the
    offset of that character in `text`."""
    out, index, space = [], [], False
    for i, ch in enumerate(text):
        if ch.isspace():
            space = bool(out)
            continue
        if space:
            out.append(" ")
            index.append(i)
            space = False
        out.append(ch)
        index.append(i)
    return "".join(out), index


@dataclass
class Anchor:
    clause_id: str
    heading: Optional[str]
    level: int
    anchor: str


def spans_from_anchors(text: str, anchors: Sequence[Anchor], offset: int = 0) -> List[Span]:
    """Clause spans starting at each anchor, in order. Raises
    LLMInvalidOutput when an anchor is not found after the previous one."""
    norm, index = _normalized(text)
    folded = norm.casefold()
    found: List[tuple] = []
    pos = 0
    for a in anchors:
        needle = " ".join(a.anchor.split())
        if not needle:
            raise LLMInvalidOutput(f"Clause {a.clause_id} has an empty anchor")
        at = norm.find(needle, pos)
        if at < 0:
            at = folded.find(needle.casefold(), pos)
        if at < 0:
            raise LLMInvalidOutput(f"Clause {a.clause_id}'s opening words are not in the document, in order")
        found.append((index[at] + offset, a))
        pos = at + len(needle)

    spans: List[Span] = []
    for i, (start, a) in enumerate(found):
        end = found[i + 1][0] if i + 1 < len(found) else offset + len(text)
        spans.append(Span(a.clause_id, a.heading, a.level, start, end))
    return spans


def _chars(text: str) -> int:
    return sum(1 for ch in text if not ch.isspace())


def coverage(text: str, spans: Sequence[Span]) -> float:
    """Share of the document's non-space characters held by the clauses."""
    total = _chars(text)
    if not total:
        return 0.0
    return round(min(1.0, sum(_chars(text[s.start:s.end]) for s in spans) / total), 4)


def preamble_share(text: str, spans: Sequence[Span]) -> float:
    """Share of the document before the first clause. A large one means the
    numbering that was found is probably not the contract's clauses."""
    total = _chars(text)
    head = sum(_chars(text[s.start:s.end]) for s in spans if s.preamble)
    return head / total if total else 0.0


def with_preamble(text: str, spans: List[Span]) -> List[Span]:
    """Keep the text before the first clause as a Preamble clause."""
    if spans and text[: spans[0].start].strip():
        return [Span("0", "Preamble", 0, 0, spans[0].start, preamble=True)] + spans
    return spans


def clause_text(text: str, span: Span) -> str:
    return text[span.start:span.end].strip()

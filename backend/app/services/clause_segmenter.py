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
# 11th to 19th: "الحادية عشرة", "الثاني عشر"…; 20th and on are rarely
# written in words in contracts.
_AR_TEENS = {"الحادية": 11, "الحادي": 11, **{k: v + 10 for k, v in _AR_ORDINALS.items() if 2 <= v <= 9}}
_AR_ORDINALS.update({"العشرون": 20, "العشرين": 20})
_FR_FIRST = {"premier", "première", "premiere", "1er", "1ère", "1ere"}

# Only the forms below count as a number, so a body line such as "Section
# headings are for convenience" never starts a clause. Arabic ordinals are
# two words from the 11th on ("الحادية عشرة").
_ARTICLE = re.compile(
    rf"^(?:article|art\.|clause|section|المادة|مادة|البند|بند)\s+"
    rf"(?P<num>{_NUM}(?:[.\-]{_NUM})*(?![0-9A-Za-z])|[IVXLC]{{1,6}}\b|premi[eè]re?\b|1er\b|1[eè]re\b"
    rf"|[\u0621-\u064a]+(?:\s+عشرة?)?)"
    rf"\s*(?:[:.\-–—)]\s*)?(?P<rest>.*)$",
    re.IGNORECASE,
)
# A clause's text starts with a word or a quote, never a digit or a "/":
# "3 / 12" (a page footer) and "4 000 DA" (an amount) are body text.
_REST = r"(?P<rest>(?:[^\W\d_]|[\"“«'(\[]).*)"
# "1.1 text" may use a space; a lone "3" needs "3." or "3)".
_DOTTED = re.compile(rf"^(?P<num>{_NUM}(?:\.{_NUM})+)(?:[.)]\s*|\s+){_REST}$|^(?P<one>{_NUM})[.)]\s*{_REST.replace('rest', 'rest1')}$")
_ROMAN = re.compile(rf"^(?P<num>[IVXLC]{{1,6}})[.)]\s+{_REST}$")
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
    first, _, teen = num.partition(" ")
    if teen.strip() in ("عشر", "عشرة") and first in _AR_TEENS:
        return [_AR_TEENS[first]]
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
    head, sep, tail = rest.partition(":")
    if sep and tail.strip() and 0 < len(head.split()) <= 6:
        return head.strip()
    # A short line with no sentence ending is a title: either it has a body
    # under it, or it only heads the sub-clauses that follow ("1. Definitions").
    # One ending in ":" introduces a list ("Supplier shall:").
    if len(rest) <= 80 and not rest.endswith((".", ";", ",", ":")) and (has_body or len(rest.split()) <= 8):
        return rest
    return None


def _lines(text: str):
    pos = 0
    for line in text.splitlines(keepends=True):
        yield pos, line
        pos += len(line)


def _is_table_of_contents(text: str, starts: list, upto: int) -> bool:
    """True when every clause found so far is a single short line, as in
    a contents list ("Article 1 - Objet", "Article 2 - Durée"…)."""
    bounds = [s[0] for s in starts] + [upto]
    return all(
        "\n" not in text[a:b].strip() and _chars(text[a:b]) <= 80 for a, b in zip(bounds, bounds[1:])
    )


def segment_by_numbering(text: str) -> List[Span]:
    """Clause spans from the document's own numbering; [] if it has fewer
    than two numbered clauses (the caller then falls back to anchors)."""
    starts = []  # (offset, path, rest)
    current: List[int] = []
    # The style ("Article N", "1.", "I.") that numbered the first clause owns
    # the top level: a "1. / 2." list inside "Article 1" is body text, not
    # clause 2 (which would swallow the real "Article 2").
    top_style = None
    for offset, line in _lines(text):
        stripped = line.strip()
        if not stripped:
            continue
        match = _ARTICLE.match(stripped) or _DOTTED.match(stripped) or _ROMAN.match(stripped)
        if not match:
            continue
        num = match.group("num") or match.group("one")
        rest = match.group("rest") if match.group("rest") is not None else match.group("rest1")
        path = _path(num)
        if path == [1] and starts and match.re is top_style and _is_table_of_contents(text, starts, offset):
            # The numbering starts again after a table of contents: the
            # contents lines become part of the preamble.
            starts, current = [], []
        if path is None or not _continues(path, current):
            continue
        if len(path) == 1:
            if top_style is None:
                top_style = match.re
            elif match.re is not top_style:
                continue
        current = path
        starts.append((offset + (len(line) - len(line.lstrip())), path, rest))
    if len(starts) < 2:
        return []

    spans: List[Span] = []
    for i, (start, path, rest) in enumerate(starts):
        end = starts[i + 1][0] if i + 1 < len(starts) else len(text)
        has_body = "\n" in text[start:end].strip()
        spans.append(Span(".".join(map(str, path)), _heading(rest, has_body), len(path), start, end))
    return with_preamble(text, spans)


_QUOTES = "\"“”«»„‟"
_APOSTROPHES = "'’‘`´"
# Arabic short vowels, shadda, sukun, dagger alif and tatweel: a model often
# drops or adds them when it copies text.
_AR_MARKS = "[\u064b-\u065f\u0670\u0640]*"


def _anchor_pattern(anchor: str) -> Optional[re.Pattern]:
    """A pattern for `anchor` in the source: any run of whitespace between
    words, any case, any quote or apostrophe style, Arabic marks optional."""
    words = []
    for word in anchor.split():
        out = []
        for ch in word:
            if re.fullmatch(_AR_MARKS[:-1], ch):
                continue
            if ch in _QUOTES:
                # French guillemets carry inner spaces ("« paie »"); a copy
                # in straight quotes doesn't.
                out.append(rf"\s*[{re.escape(_QUOTES)}]\s*")
            elif ch in _APOSTROPHES:
                out.append(f"[{re.escape(_APOSTROPHES)}]")
            else:
                out.append(re.escape(ch))
            out.append(_AR_MARKS)
        if out:
            words.append("".join(out))
    return re.compile(r"\s+".join(words), re.IGNORECASE) if words else None


@dataclass
class Anchor:
    clause_id: str
    heading: Optional[str]
    level: int
    anchor: str


def spans_from_anchors(text: str, anchors: Sequence[Anchor], offset: int = 0) -> List[Span]:
    """Clause spans starting at each anchor, in order. Raises
    LLMInvalidOutput when an anchor is not found after the previous one."""
    found: List[tuple] = []
    pos = 0
    for a in anchors:
        pattern = _anchor_pattern(a.anchor)
        if pattern is None:
            raise LLMInvalidOutput(f"Clause {a.clause_id} has an empty anchor")
        match = pattern.search(text, pos)
        if not match:
            raise LLMInvalidOutput(f"Clause {a.clause_id}'s opening words are not in the document, in order")
        found.append((match.start() + offset, a))
        pos = match.end()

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

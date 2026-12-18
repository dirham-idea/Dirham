"""Split an official law text into articles (#24, FR-LAW-04).

Input is the law's text as extracted from the Journal Officiel (JORADP) PDF,
in French or Arabic. Output is one entry per article, verbatim: the splitter
never rewrites article text, it only cuts at article markers and drops the
JO's running page headers that extraction glued into the flow.

What the real extraction looks like (Loi 18-07, JO 2018 n°34):
- French markers often sit mid-line (`… données. Art. 21. — Le …`); the
  first is `Art. 1er. —`. Lower-case `article 43` is a cross-reference, not
  a marker.
- Arabic markers are `المادة N :`, often with a shadda (`المادّة`), and
  article 1 is the word `الأولى`.
- Two-column pages can come out of order (Art. 66 after Art. 75), so
  articles are re-sorted by number and the result reports gaps and
  duplicates. A split with problems is a draft for a person to fix, never
  something to import as-is.
"""
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

SHADDA = "ّ"

# `Art. 1er. —`, `Art. 21. —`, `Article 3 :` (dash or colon after the number).
_FR_MARKER = re.compile(r"(?<![\w’'])Art(?:icle)?\.?\s+(\d+)(?:\s*er)?\s*\.?\s*[—–-]{1,2}\s*|(?<![\w’'])Article\s+(\d+)(?:\s*er)?\s*:\s*")
# `المادة 2 :` / `المادة الأولى :` (shadda already stripped for matching).
_AR_ORDINALS = {"الأولى": 1, "الاولى": 1}
_AR_MARKER = re.compile(r"(?<![؀-ۿ])المادة\s+(\d+|الأولى|الاولى)\s*[:：]\s*")

# Running headers the JO prints on every page, as extraction renders them.
_FR_HEADERS = [
    re.compile(r"JOURNAL OFFICIEL DE LA REPUBLIQUE ALGERIENNE N°\s*\d+\s*", re.I),
    re.compile(r"\d{1,2}\s+\w+\s+\d{4}\s+\d{1,2}\s+\w+\s+\d{4}\s*(?=\n)"),
]
def _shadda_tolerant(pattern: str) -> str:
    """Let an optional shadda follow every Arabic letter: the JO prints the
    same header both with and without them (`للجمهوريّة` / `للجمهورية`)."""
    return re.sub(r"([\u0621-\u064A])", "\\1\u0651?", pattern)


_AR_HEADERS = [
    re.compile(_shadda_tolerant(r"ية للجمهورية الجزائرية\s*/\s*العدد\s*\d+\s*الجريدة الرسم\s*")),
    re.compile(_shadda_tolerant(r"الجريدة الرسمية للجمهورية الجزائرية\s*/\s*العدد\s*\d+\s*")),
]


@dataclass
class SplitArticle:
    number: int
    text: str


@dataclass
class SplitResult:
    lang: str
    articles: List[SplitArticle] = field(default_factory=list)
    preamble: str = ""
    missing: List[int] = field(default_factory=list)  # gaps in 1..max
    duplicates: List[int] = field(default_factory=list)
    suspect: Dict[int, List[str]] = field(default_factory=dict)  # article -> extraction defects seen

    @property
    def complete(self) -> bool:
        return bool(self.articles) and not self.missing and not self.duplicates


# Extraction defects seen in the Arabic JO text. They can't be repaired
# safely (the original order is lost), so they are flagged for the reviewer.
_AR_SUSPECTS = [
    # thousands groups written backwards: `000.100 دج` for `100.000 دج`
    ("reversed number groups", re.compile(r"(?<!\d)0{3}[.,]\d{3}")),
    # a letter cut off from its word, left with a spaced shadda: `إ ّ`
    ("broken word (spaced shadda)", re.compile(r"[\u0621-\u064A] \u0651(?=\s|$)")),
    # a line that starts with the second half of إلا / ألا
    ("line starts mid-word", re.compile(r"(?m)^لا (?=[\u0621-\u064A])")),
]


def ar_suspects(text: str) -> List[str]:
    return [label for label, pattern in _AR_SUSPECTS if pattern.search(text)]


def strip_headers(text: str, lang: str) -> str:
    for pattern in _AR_HEADERS if lang == "ar" else _FR_HEADERS:
        text = pattern.sub("", text)
    return text


def _normalise_spaces(text: str) -> str:
    return re.sub(r"[ \t]+", " ", re.sub(r"\s*\n\s*", "\n", text)).strip()


def split_articles(text: str, lang: str, expected_last: Optional[int] = None) -> SplitResult:
    """Cut `text` at article markers. Article text keeps its own words and
    line breaks (whitespace runs collapsed); Arabic keeps its shadda: only
    the marker matching ignores it."""
    if lang not in ("fr", "ar"):
        raise ValueError(f"unsupported language {lang!r}")
    text = strip_headers(text, lang)
    if lang == "ar":
        # Match on a shadda-free copy, cut the original at the same places.
        # Removing a character shifts offsets, so map them back.
        keep = [i for i, ch in enumerate(text) if ch != SHADDA]
        probe = "".join(text[i] for i in keep)
        marks = [(keep[m.start()], keep[m.end() - 1] + 1, m.group(1)) for m in _AR_MARKER.finditer(probe)]
        to_int = lambda g: _AR_ORDINALS.get(g) or int(g)  # noqa: E731
    else:
        marks = [(m.start(), m.end(), m.group(1) or m.group(2)) for m in _FR_MARKER.finditer(text)]
        to_int = int

    result = SplitResult(lang=lang)
    if not marks:
        result.preamble = _normalise_spaces(text)
        return result
    result.preamble = _normalise_spaces(text[: marks[0][0]])

    by_number: Dict[int, SplitArticle] = {}
    for idx, (_, end, raw_number) in enumerate(marks):
        number = to_int(raw_number)
        body_end = marks[idx + 1][0] if idx + 1 < len(marks) else len(text)
        body = _normalise_spaces(text[end:body_end])
        if number in by_number:
            result.duplicates.append(number)
            continue
        by_number[number] = SplitArticle(number=number, text=body)

    result.articles = [by_number[n] for n in sorted(by_number)]
    if lang == "ar":
        result.suspect = {a.number: found for a in result.articles if (found := ar_suspects(a.text))}
    last = max(expected_last or 0, max(by_number))
    result.missing = [n for n in range(1, last + 1) if n not in by_number]
    return result


def verbatim(article_text: str, source_text: str) -> bool:
    """Whether an article's text appears in the source once whitespace and
    the JO's page headers are ignored: the check that splitting added or
    changed nothing."""
    squash = lambda s: re.sub(r"\s+", "", s)  # noqa: E731
    return squash(article_text) in squash(source_text)


def split_report(results: Sequence[SplitResult]) -> str:
    lines = []
    for r in results:
        status = "complete" if r.complete else "NEEDS REVIEW"
        lines.append(
            f"{r.lang}: {len(r.articles)} articles ({status})"
            + (f", missing {r.missing}" if r.missing else "")
            + (f", duplicate markers {r.duplicates}" if r.duplicates else "")
            + (f", {len(r.suspect)} articles with extraction defects to check: {sorted(r.suspect)}" if r.suspect else "")
        )
    return "\n".join(lines)

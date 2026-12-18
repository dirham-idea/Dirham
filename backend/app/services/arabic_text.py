"""Repair Arabic lines that PDF text extraction wrote in visual (reversed)
order (#41).

In the JORADP export, some Arabic lines (7% of 2018 chunks, plus table cells
and place names in every year) keep the right word order but spell each word
backwards: `ىدامج ىلولأا` for `جمادى الأولى`. Lam ligature clusters (لا لأ لج لم
لمخ …) are the exception: the PDF keeps them in logical order inside the
reversed word, so a plain character reversal scrambles them. Measured on the
2018–2026 Arabic full text: fully reversed chunks fall from 386 to 3, and
correctly written lines are left alone.

Letters the extraction actually dropped cannot be restored here, so the
original text is always kept next to the repaired one.
"""
import re
from typing import Tuple

ARABIC_RUN = re.compile(r"[ء-يّٰـ]+")
SHADDA = "ّ"
ALEFS = "اأإآ"

# Short words that are frequent in legal text, and their reversed spelling.
_FORWARD_WORDS = {"من", "في", "على", "إلى", "عن", "أن", "التي", "الذي", "هذا", "سنة", "عام"}
_REVERSED_WORDS = {w[::-1] for w in _FORWARD_WORDS}

# One-letter prefixes that can sit before the article (و ف ب ك ل): in a
# reversed word they come after it, at the raw end.
PROCLITICS = "وفبكل"
# Article + lam ligature at the end of a reversed word: `…لما` is `الم…`,
# `…لماو` is `والم…`.
_ARTICLE_CLUSTER_AT_END = re.compile(
    r"(ل[مجحخ]+|ل[" + ALEFS + r"])ا([" + PROCLITICS + r"]{0,2})$"
)


def _signals(line: str) -> Tuple[int, int]:
    forward = reversed_ = 0
    for word in (t.replace(SHADDA, "") for t in ARABIC_RUN.findall(line)):
        if not word:
            continue
        forward += 2 * (word in _FORWARD_WORDS)
        reversed_ += 2 * (word in _REVERSED_WORDS)
        if len(word) >= 3:
            forward += word.startswith("ال") + word.endswith("ة")
        # ى and ة only ever end an Arabic word; starting one means it's reversed.
        reversed_ += 2 * (len(word) > 1 and word[0] in "ىة")
    return forward, reversed_


def is_reversed_line(line: str) -> bool:
    forward, reversed_ = _signals(line)
    return reversed_ > forward and reversed_ >= 2


def unreverse_word(raw: str) -> str:
    """Spell one reversed word forwards, keeping lam ligature clusters whole.

    A lam-alef pair inside the word is a ligature (kept in logical order); at
    the very start of the raw word it is a reversed word-final `ال`, and at the
    end (before any prefix letters) a reversed article, so both of those are
    plain letters.
    """
    tail = []
    article = _ARTICLE_CLUSTER_AT_END.search(raw)
    if article:
        tail = [article.group(1), "ا", *article.group(2)]
        raw = raw[: article.start()]

    units = []
    i, n = 0, len(raw)
    while i < n:
        lam_alef = raw[i] == "ل" and i + 1 < n and raw[i + 1] in ALEFS
        at_raw_start = i == 0
        # a reversed article (always a bare alef: ال, never أل), possibly
        # followed by its prefix letters
        is_raw_final_article = (
            not tail
            and lam_alef
            and raw[i + 1] == "ا"
            and n - (i + 2) <= 2
            and all(c in PROCLITICS for c in raw[i + 2 :])
        )
        if lam_alef and not at_raw_start and not is_raw_final_article:
            units.append(raw[i : i + 2])
            i += 2
        else:
            units.append(raw[i])
            i += 1
    return "".join(reversed(units + tail))


def repair_reversed_arabic(text: str) -> Tuple[str, int]:
    """Return the text with reversed Arabic lines repaired, and how many lines
    were changed. Lines that read correctly (and non-Arabic text) are untouched."""
    lines = text.split("\n")
    fixed = 0
    for idx, line in enumerate(lines):
        if is_reversed_line(line):
            lines[idx] = ARABIC_RUN.sub(lambda m: unreverse_word(m.group(0)), line)
            fixed += 1
    return "\n".join(lines), fixed

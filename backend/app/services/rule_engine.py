import re
from typing import List, Dict, Any

RULE_CATEGORIES = {
    "HIGH_RISK_TERMS": "Detects specific high-risk or prohibited language.",
    "MISSING_ELEMENTS": "Checks for the absence of mandatory structural elements or keywords.",
    "FORMAT_CONSISTENCY": "Ensures data points and formatting conform to standards.",
}

class RuleEngineService:

    def __init__(self, logger: Any = None):
        self.logger = logger if logger else print

    def _get_all_rules(self) -> List[Dict[str, Any]]:
        return [
            {
                "id": "R001",
                "category": "HIGH_RISK_TERMS",
                "description": "Flag unlimited liability language.",
                "check": lambda clause: "unlimited liability" in clause.lower(),
                "flag_message": "Clause contains 'Unlimited Liability', which is highly restricted.",
            },
            {
                "id": "R002",
                "category": "HIGH_RISK_TERMS",
                "description": "Flag explicit one-sided termination language (e.g., 'Party A may terminate... Party B may not.').",
                "check": lambda clause: re.search(r"Party \w may terminate.*Party \w cannot", clause, re.IGNORECASE),
                "flag_message": "Clause suggests a significantly unbalanced termination right.",
            },
            {
                "id": "R003",
                "category": "MISSING_ELEMENTS",
                "description": "In Indemnity clauses, verify the presence of the word 'indemnify'.",
                "check": lambda clause, clause_type, **kwargs: clause_type == 'INDEMNITY' and 'indemnify' not in clause.lower(),
                "flag_message": "Indemnity clause may be missing the key operative word 'indemnify'.",
            },
            {
                "id": "R004",
                "category": "FORMAT_CONSISTENCY",
                "description": "Check if a number greater than 1000 appears without a currency symbol ($€£).",
                "check": lambda clause: re.search(r'(?<![\$€£])\s\d{4,}', clause),
                "flag_message": "Potential monetary amount detected without an explicit currency denomination.",
            },
        ]

    def apply_rules(self, clause_text: str, clause_context: Dict[str, Any] = None) -> List[Dict[str, str]]:
        if not clause_text or not isinstance(clause_text, str):
            self.logger("Error: Invalid clause text provided to RuleEngineService.")
            return []

        triggered_flags = []
        clause_context = clause_context if clause_context is not None else {}

        for rule in self._get_all_rules():
            try:
                # FIX: Check if the function expects more than 1 positional argument (i.e., needs context)
                num_total_positional_args = rule["check"].__code__.co_argcount 

                if num_total_positional_args > 1:
                    # Execute context-aware rule, passing clause_text positionally and context keywords
                    is_triggered = rule["check"](clause_text, **clause_context)
                else:
                    # Execute simple rule
                    is_triggered = rule["check"](clause_text)

                if is_triggered:
                    flag = {
                        "rule_id": rule["id"],
                        "category": rule["category"],
                        "description": rule["description"],
                        "flag": rule["flag_message"],
                    }
                    triggered_flags.append(flag)

            except Exception as e:
                self.logger(f"Error executing rule {rule['id']} on clause: {e}")

        return triggered_flags

# ============= Numeric law limits (FR-LAW-07, #26) =============
#
# Limits come from law articles (law_library.NumericLimit, stored on the
# graph's Article nodes). A clause is about a topic when it contains one of
# the topic's terms; every duration in it is then compared with the limit.
# Deterministic: no LLM, so the finding's citation is the limit's own quote.

import unicodedata
from dataclasses import dataclass, field
from typing import Optional

# Topic -> terms (French, English, Arabic), matched on normalized text
# (lower case, no accents or Arabic diacritics).
LAW_TOPICS: Dict[str, List[str]] = {
    "employment.trial_period": ["periode d'essai", "periode d essai", "trial period", "probation period",
                                "probationary period", "فترة التجربة", "مدة التجربة", "فترة تجريبية"],
    "employment.notice_period": ["preavis", "notice period", "مهلة الاشعار", "الاشعار المسبق"],
    "data.rectification_delay": ["rectification", "rectifier", "rectify", "تصحيح"],
}

_UNIT_DAYS = {"day": 1, "week": 7, "month": 30, "year": 365}
_UNITS = [
    ("day", r"jours?|days?|ايام|يوما|يوم"),
    ("week", r"semaines?|weeks?|اسابيع|اسبوعا|اسبوع"),
    ("month", r"mois|months?|اشهر|شهرا|شهور|شهر"),
    ("year", r"annees?|ans?|years?|سنوات|سنه|اعوام|عاما|عام"),  # normalized: ة is folded to ه
]
_WORD_NUMBERS = {
    "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8,
    "neuf": 9, "dix": 10, "quinze": 15, "vingt": 20, "trente": 30, "soixante": 60, "quatre-vingt-dix": 90,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "fifteen": 15, "twenty": 20, "thirty": 30, "sixty": 60, "ninety": 90,
}
# "trente (30) jours", "30 jours", "thirty days", "ثلاثين (30) يوما", "6 أشهر"
_DURATION = re.compile(
    r"(?:(?P<word>[a-z-]+)\s*)?(?:\(\s*(?P<pnum>\d+(?:[.,]\d+)?)\s*\)|(?P<num>\d+(?:[.,]\d+)?))?\s*(?P<unit>"
    + "|".join(f"(?P<{u}>{rx})" for u, rx in _UNITS)
    + r")(?![a-z؀-ۿ])"
)


def normalize(text: str) -> str:
    """Lower case, no Latin accents or Arabic diacritics, unified apostrophes
    and whitespace, alef/ya/ta-marbuta variants folded. Shared with the
    citation check so a quote and its article compare alike."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))  # accents + harakat/shadda
    text = text.replace("ـ", "")  # tatweel
    text = re.sub("[أإآٱ]", "ا", text).replace("ى", "ي").replace("ة", "ه")
    text = re.sub(r"[’‘`´ʼ]", "'", text)
    text = re.sub(r"[«»“”\"]", " ", text)
    return re.sub(r"\s+", " ", text).strip().casefold()


@dataclass
class Duration:
    value: float
    unit: str
    text: str

    @property
    def days(self) -> float:
        return self.value * _UNIT_DAYS[self.unit]


def parse_durations(text: str) -> List[Duration]:
    """Every "<number> <unit>" in the text. The number can be digits, a
    French/English word, or both ("trente (30) jours")."""
    found = []
    norm = normalize(text)
    for m in _DURATION.finditer(norm):
        raw = m.group("pnum") or m.group("num")
        if raw:
            value = float(raw.replace(",", "."))
        elif m.group("word") in _WORD_NUMBERS:
            value = float(_WORD_NUMBERS[m.group("word")])
        else:
            continue
        unit = next(u for u, _ in _UNITS if m.group(u))
        start = m.start("word") if m.group("word") in _WORD_NUMBERS else m.start("unit") if not raw else (
            m.start("pnum") - 1 if m.group("pnum") else m.start("num"))
        found.append(Duration(value=value, unit=unit, text=norm[start:m.end()].strip()))
    return found


@dataclass
class LawLimit:
    """A NumericLimit with the article it comes from (plain data, so it can
    cross to the compliance thread)."""
    article_id: str
    law_title: Optional[str]
    number: Optional[int]
    topic: str
    unit: str
    quote: str
    max: Optional[float] = None
    min: Optional[float] = None
    exceptions: List[str] = field(default_factory=list)


def _breach(d: Duration, limit: LawLimit) -> Optional[str]:
    # Same unit: compare as written. Otherwise in days (a month as 30).
    value = d.value if d.unit == limit.unit else d.days / _UNIT_DAYS[limit.unit]
    if limit.max is not None and value > limit.max:
        return "max"
    if limit.min is not None and value < limit.min:
        return "min"
    return None


def evaluate_law_limits(clauses: List[Any], limits: List[LawLimit]) -> List[Dict[str, Any]]:
    """ComplianceFinding-shaped dicts, one per (clause, limit) breached.
    `clauses` are objects with clause_id, heading and text."""
    findings: List[Dict[str, Any]] = []
    for clause in clauses:
        norm = normalize(clause.text)
        durations = None
        for limit in limits:
            terms = LAW_TOPICS.get(limit.topic)
            if not terms or not any(normalize(t) in norm for t in terms):
                continue
            if durations is None:
                durations = parse_durations(clause.text)
            for d in durations:
                side = _breach(d, limit)
                if not side:
                    continue
                bound = limit.max if side == "max" else limit.min
                word = "maximum" if side == "max" else "minimum"
                where = f"{limit.law_title or limit.article_id}, article {limit.number}"
                description = (
                    f"The clause sets {d.text} where {where} sets a {word} of {bound:g} {limit.unit}(s): "
                    f"\"{limit.quote}\"."
                )
                if limit.exceptions:
                    description += f" Exceptions in the law: {'; '.join(limit.exceptions)}."
                findings.append({
                    "finding_id": f"LAW-{len(findings) + 1:03d}",
                    "finding_type": "legal_risk",
                    "domain": "legal",
                    "severity": "high",
                    "impact": "significant",
                    # The comparison is exact; the reading of the clause (is
                    # this duration the one the law limits?) is the only doubt.
                    "confidence_score": 0.9,
                    "title": f"{limit.topic.split('.')[-1].replace('_', ' ').capitalize()} exceeds the legal {word}"
                    if side == "max" else
                    f"{limit.topic.split('.')[-1].replace('_', ' ').capitalize()} is below the legal {word}",
                    "description": description,
                    "affected_clauses": [{"clause_id": str(clause.clause_id), "heading": clause.heading,
                                          "excerpt": d.text[:200]}],
                    "law_references": [{"article_id": limit.article_id, "quote": limit.quote}],
                    "remediation_actions": [{"action_type": "amend_clause", "priority": 1,
                                             "description": f"Bring it within the {word} of {bound:g} {limit.unit}(s)."}],
                    "source": "rule_engine",
                })
                break  # one finding per clause and limit
    return findings

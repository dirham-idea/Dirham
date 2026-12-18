"""Cross-domain risks (FR-FIELD-07, #52).

Some risks only appear when facts from several law domains are combined:
a service agreement whose terms show subordination is, under Law 90-11, an
employment relation, which neither the commercial nor the labor specialist
sees alone. The rules are data (`app/law_corpus/cross/<jurisdiction>.yaml`)
and are evaluated here, deterministically, over the contract's verified
facts (#4). A fact that is absent or unclear never satisfies an indicator.

Each risk cites articles of the law library. The pack's schema checks that
every fact exists, every article exists and every quote is in its official
text; at run time the quotes are checked again against the library before a
risk is raised (the same rule as FR-LAW-06: never re-typed law).
"""
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterable, List, Literal, Optional

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

from app.dto.contract_facts import FACT_SCHEMAS
from app.services.law_citations import quote_matches
from app.services.rule_engine import normalize

CROSS_DIR = Path(__file__).resolve().parent.parent / "law_corpus" / "cross"
LAW_DIR = Path(__file__).resolve().parent.parent / "law_corpus"
SOURCE = "cross_domain_rule"


class Indicator(BaseModel):
    fact: str  # "Schema.field"
    equals: Any = True
    weight: float = 1.0

    @field_validator("fact")
    @classmethod
    def _known_fact(cls, v: str) -> str:
        schema, _, name = v.partition(".")
        model = FACT_SCHEMAS.get(schema)
        if model is None or name not in model.model_fields:
            raise ValueError(f"unknown fact {v!r} (Schema.field from dto/contract_facts.py)")
        return v


class Condition(BaseModel):
    mode: Literal["all", "weighted"] = "all"
    threshold: Optional[float] = None
    indicators: List[Indicator] = Field(min_length=1)

    @model_validator(mode="after")
    def _threshold(self):
        if self.mode == "weighted" and not self.threshold:
            raise ValueError("a weighted condition needs a threshold")
        return self


class RuleArticle(BaseModel):
    article_id: str
    domain: str
    quote: str = Field(min_length=20)


class Triggers(BaseModel):
    categories: List[str] = []
    keywords: Dict[str, List[str]] = {}


class Review(BaseModel):
    status: Literal["draft", "machine_verified", "reviewed"] = "draft"
    reviewed_by: Optional[str] = None


class CrossRule(BaseModel):
    id: str
    title: str
    title_ar: Optional[str] = None
    description: str
    description_ar: Optional[str] = None
    domains: List[str] = Field(min_length=2)
    severity: Literal["critical", "high", "medium", "low"]
    verdict: str
    triggers: Triggers = Triggers()
    condition: Condition
    articles: List[RuleArticle] = Field(min_length=1)
    remediation: Optional[str] = None
    review: Review = Review()

    @property
    def schemas(self) -> List[str]:
        return list(dict.fromkeys(i.fact.split(".")[0] for i in self.condition.indicators))


class CrossPack(BaseModel):
    jurisdiction: str
    rules: List[CrossRule] = []


def _library_articles(jurisdiction: str) -> Dict[str, Dict[str, Optional[str]]]:
    """{article_id: {fr, ar}} of the jurisdiction's law files."""
    from app.services.law_library import article_id, load_law_file

    out: Dict[str, Dict[str, Optional[str]]] = {}
    for path in sorted((LAW_DIR / jurisdiction.lower()).glob("*.yaml")):
        law = load_law_file(path)
        for a in law.articles:
            out[article_id(law.law_id, a.number, a.suffix)] = {"fr": a.text_fr, "ar": a.text_ar}
    return out


def validate_pack(pack: CrossPack, articles: Dict[str, Dict[str, Optional[str]]]) -> CrossPack:
    """Unknown domains, articles and quotes not in the official text are
    rejected, so a bad pack fails CI, not a compliance run."""
    from app.services.law_domains import registry

    slugs = set(registry().slugs)
    ids = set()
    for rule in pack.rules:
        if rule.id in ids:
            raise ValueError(f"duplicate cross-domain rule id {rule.id!r}")
        ids.add(rule.id)
        unknown = [d for d in rule.domains if d not in slugs]
        if unknown:
            raise ValueError(f"rule {rule.id}: unknown domains {unknown}")
        for a in rule.articles:
            if a.domain not in rule.domains:
                raise ValueError(f"rule {rule.id}: article {a.article_id} is filed under {a.domain!r}, not one of the rule's domains")
            text = articles.get(a.article_id)
            if text is None:
                raise ValueError(f"rule {rule.id}: unknown article {a.article_id!r} (not in the law library)")
            if not quote_matches(a.quote, text["fr"], text["ar"]):
                raise ValueError(f"rule {rule.id}: the quote for {a.article_id} is not in its official text")
        if rule.review.status == "reviewed" and not rule.review.reviewed_by:
            raise ValueError(f"rule {rule.id}: a reviewed rule names its reviewer (reviewed_by)")
    return pack


def load_pack(path: Path, articles: Optional[Dict[str, Dict[str, Optional[str]]]] = None) -> CrossPack:
    pack = CrossPack.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))
    return validate_pack(pack, articles if articles is not None else _library_articles(pack.jurisdiction))


@lru_cache(maxsize=None)
def rules(jurisdiction: str = "DZ") -> tuple:
    path = CROSS_DIR / f"{jurisdiction.lower()}.yaml"
    return tuple(load_pack(path).rules) if path.exists() else ()


def _jurisdiction() -> str:
    from app.config import settings

    return settings.LAW_JURISDICTION


def triggered_schemas(category: Optional[str], texts: Iterable[str], pack: Optional[Iterable[CrossRule]] = None) -> List[str]:
    """The facts schemas of every rule whose triggers fire: the contract's
    category, or one of the trigger words in a clause."""
    folded = [normalize(t) for t in texts if t]
    out: List[str] = []
    for rule in (pack if pack is not None else rules(_jurisdiction())):
        words = [normalize(w) for ws in rule.triggers.keywords.values() for w in ws if w]
        fired = (category in rule.triggers.categories) or any(w in t for t in folded for w in words)
        if fired:
            out += [s for s in rule.schemas if s not in out]
    return out


def _fact(facts: Dict[str, Any], path: str) -> Optional[Dict[str, Any]]:
    schema, _, name = path.partition(".")
    fact = ((facts or {}).get(schema) or {}).get(name)
    return fact if isinstance(fact, dict) else None


def evaluate(rule: CrossRule, facts: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """{score, fired: [{fact, clause_id, source_quote, weight}]} when the
    condition holds, else None. Only `found` facts count."""
    fired, score = [], 0.0
    for ind in rule.condition.indicators:
        fact = _fact(facts, ind.fact)
        if not fact or fact.get("status") != "found" or fact.get("value") != ind.equals:
            if rule.condition.mode == "all":
                return None
            continue
        fired.append({"fact": ind.fact, "clause_id": fact.get("clause_id"), "source_quote": fact.get("source_quote"),
                      "weight": ind.weight})
        score += ind.weight
    if rule.condition.mode == "weighted" and score < (rule.condition.threshold or 0):
        return None
    return {"score": score, "fired": fired}


def risks(
    facts_record: Optional[Dict[str, Any]],
    pack: Optional[Iterable[CrossRule]] = None,
    articles: Optional[Dict[str, Dict[str, Optional[str]]]] = None,
) -> List[Dict[str, Any]]:
    """The cross-domain risks raised by the contract's facts, as findings.
    No facts (failed or never read) raises nothing and says nothing here:
    the facts record carries its own failure."""
    if not facts_record or facts_record.get("status") == "failed":
        return []
    facts = facts_record.get("facts") or {}
    pack = list(pack if pack is not None else rules(_jurisdiction()))
    library = articles if articles is not None else (_library_articles(_jurisdiction()) if pack else {})
    out = []
    for rule in pack:
        hit = evaluate(rule, facts)
        if hit is None:
            continue
        refs = []
        for a in rule.articles:
            text = library.get(a.article_id)
            if text and quote_matches(a.quote, text["fr"], text["ar"]):
                refs.append({"article_id": a.article_id, "quote": a.quote, "domain": a.domain})
        if not refs:
            continue  # never a legal risk without its verified legal basis
        clause_ids = list(dict.fromkeys(str(f["clause_id"]) for f in hit["fired"] if f.get("clause_id")))
        out.append({
            "finding_id": f"CROSS-{rule.id}",
            "finding_type": "legal_risk",
            "domain": "legal",
            "severity": rule.severity,
            "impact": "significant" if rule.severity in ("critical", "high") else "moderate",
            "confidence_score": 0.8 if rule.review.status == "reviewed" else 0.6,
            "title": rule.title,
            "title_ar": rule.title_ar,
            "description": rule.description,
            "description_ar": rule.description_ar,
            "affected_clauses": [{"clause_id": cid} for cid in clause_ids],
            "law_references": [{"article_id": r["article_id"], "quote": r["quote"]} for r in refs],
            "remediation_actions": [{"action_type": "revise_clause", "description": rule.remediation, "priority": 1}]
            if rule.remediation else [],
            "source": SOURCE,
            "legal_verdict": rule.verdict,
            "law_domain": rule.domains[0],
            "law_domains": list(rule.domains),
            "cross_domain": {
                "rule_id": rule.id,
                "score": hit["score"],
                "threshold": rule.condition.threshold,
                "indicators": hit["fired"],
                "article_domains": {r["article_id"]: r["domain"] for r in refs},
                "review_status": rule.review.status,
            },
        })
    return out

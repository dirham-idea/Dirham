"""Contract templates and their mandatory elements (FR-DRAFT-01..03 #30, FR-LAW-07 #10).

One YAML per template in `app/law_corpus/templates/`. A template holds:
- `fields`: the drafting form, with any legal limit a value must respect;
- `elements`: what the law requires the contract to say, each with the
  article that requires it, quoted word for word;
- `clauses`: skeletons that fill from the form, each tagged with the elements
  and articles it is built on.

The same `elements` check every contract of that kind, drafted or uploaded:
the rules that guide creation are the rules that check. The check is plain
code (normalized text matching), so it runs with no LLM, is the same every
time, and its citations are the template's own verified quotes.
"""
import re
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

import yaml
from pydantic import BaseModel, Field, model_validator

from app.services.rule_engine import normalize

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "law_corpus" / "templates"
_PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")


class ArticleRef(BaseModel):
    law_id: str
    number: int
    quote: Optional[str] = None

    @property
    def article_id(self) -> str:
        return f"{self.law_id}-art-{self.number}"


class FieldLimit(ArticleRef):
    max: Optional[float] = None
    min: Optional[float] = None


class TemplateField(BaseModel):
    key: str
    label_fr: str
    type: Literal["text", "date", "number", "select"] = "text"
    required: bool = True
    default: Any = None
    options: List[str] = []
    limit: Optional[FieldLimit] = None


class Element(BaseModel):
    id: str
    label_fr: str
    severity: Literal["critical", "high", "medium", "low"] = "high"
    article: ArticleRef
    consequence: Optional[ArticleRef] = None
    present: List[str] = Field(min_length=1)
    vague: List[str] = []
    missing_fr: str
    vague_fr: Optional[str] = None
    consequence_fr: Optional[str] = None
    fix_fr: str


class ClauseSkeleton(BaseModel):
    id: str
    heading: str
    text: str
    elements: List[str] = []
    articles: List[ArticleRef] = []


class ContractTemplate(BaseModel):
    template_id: str
    version: int = 1
    title_fr: str
    title_ar: Optional[str] = None
    description_fr: Optional[str] = None
    category: str
    law_domain: str
    detect_any: List[str] = Field(min_length=1)
    # When set, the text must also contain one of these: "le sous-traitant"
    # is a data processor in a DPA, and only a works context makes it BTP.
    detect_context: List[str] = []
    fields: List[TemplateField]
    elements: List[Element]
    clauses: List[ClauseSkeleton]

    @model_validator(mode="after")
    def _consistent(self):
        keys = {f.key for f in self.fields}
        ids = {e.id for e in self.elements}
        for c in self.clauses:
            unknown = set(_PLACEHOLDER.findall(c.text)) - keys
            if unknown:
                raise ValueError(f"{self.template_id} clause {c.id}: unknown placeholders {sorted(unknown)}")
            if set(c.elements) - ids:
                raise ValueError(f"{self.template_id} clause {c.id}: unknown elements {sorted(set(c.elements) - ids)}")
        covered = {e for c in self.clauses for e in c.elements}
        if ids - covered:
            raise ValueError(f"{self.template_id}: elements no clause drafts: {sorted(ids - covered)}")
        return self

    def element_articles(self, element_ids: List[str]) -> List[ArticleRef]:
        by_id = {e.id: e for e in self.elements}
        return [by_id[i].article for i in element_ids]


@lru_cache(maxsize=1)
def load_templates() -> Dict[str, ContractTemplate]:
    out: Dict[str, ContractTemplate] = {}
    for path in sorted(TEMPLATES_DIR.glob("*.yaml")):
        t = ContractTemplate.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
        out[t.template_id] = t
    return out


def get_template(template_id: str) -> Optional[ContractTemplate]:
    return load_templates().get(template_id)


# ============= Checking a contract (#10) =============

def template_for(text: str, category: Optional[str]) -> Optional[ContractTemplate]:
    """The template whose kind of contract this is, if any. A template of the
    contract's own category wins; the classifier can mislabel a subcontract
    as Commercial, so a text match alone is the fallback."""
    norm = normalize(text)
    matches = [t for t in load_templates().values()
               if any(normalize(k) in norm for k in t.detect_any)
               and (not t.detect_context or any(normalize(k) in norm for k in t.detect_context))]
    if not matches:
        return None
    return next((t for t in matches if t.category == category), matches[0])


def _excerpt(text: str, term: str) -> str:
    i = normalize(text).find(term)
    # normalize keeps length for Latin text (accents fold 1:1), so the index
    # maps back closely enough for a 200-char excerpt.
    start = max(0, i - 40) if i >= 0 else 0
    return re.sub(r"\s+", " ", text[start:start + 190]).strip()


def evaluate_checklist(clauses: List[Any], template: ContractTemplate) -> Dict[str, Any]:
    """Per element: present (with the clause that has it), vague, or missing.
    `clauses` are objects with clause_id, heading and text."""
    items = []
    normed = [(c, normalize(f"{c.heading or ''} {c.text}")) for c in clauses]
    for el in template.elements:
        vague_terms = [normalize(v) for v in el.vague]
        present_terms = [normalize(p) for p in el.present]
        status, where, excerpt = "missing", None, None
        for clause, norm in normed:
            hit = next((v for v in vague_terms if v in norm), None)
            if hit:
                status, where, excerpt = "vague", clause, _excerpt(clause.text, hit)
                break
        if status == "missing":
            for clause, norm in normed:
                hit = next((p for p in present_terms if p in norm), None)
                if hit:
                    status, where, excerpt = "present", clause, _excerpt(clause.text, hit)
                    break
        items.append({
            "element_id": el.id,
            "label": el.label_fr,
            "status": status,
            "severity": el.severity,
            "clause_id": str(where.clause_id) if where else None,
            "excerpt": excerpt,
            "article_id": el.article.article_id,
            "quote": el.article.quote,
        })
    done = sum(1 for i in items if i["status"] == "present")
    return {"template_id": template.template_id, "title": template.title_fr, "law_domain": template.law_domain,
            "items": items, "present": done, "total": len(items)}


def checklist_findings(checklist: Dict[str, Any], template: ContractTemplate, clauses: List[Any]) -> List[Dict[str, Any]]:
    """ComplianceFinding-shaped dicts for each element not satisfied."""
    by_id = {e.id: e for e in template.elements}
    first = clauses[0] if clauses else None
    findings = []
    for item in checklist["items"]:
        if item["status"] == "present":
            continue
        el = by_id[item["element_id"]]
        vague = item["status"] == "vague"
        refs = [{"article_id": el.article.article_id, "quote": el.article.quote}]
        if el.consequence:
            refs.append({"article_id": el.consequence.article_id, "quote": el.consequence.quote})
        clause_id = item["clause_id"] or (str(first.clause_id) if first else "0")
        heading = next((c.heading for c in clauses if str(c.clause_id) == clause_id), None)
        findings.append({
            "finding_id": f"CHK-{template.template_id}-{el.id}",
            "finding_type": "weak_provision" if vague else "missing_clause",
            "domain": "legal",
            "severity": el.severity,
            "impact": "significant" if el.severity in ("critical", "high") else "moderate",
            # The text match is exact; the only doubt is wording the terms miss.
            "confidence_score": 0.9 if vague else 0.85,
            "title": (f"{el.label_fr} : trop vague" if vague else f"Mention obligatoire absente : {el.label_fr}"),
            "description": (el.vague_fr or el.missing_fr) if vague else el.missing_fr,
            "affected_clauses": [{"clause_id": clause_id, "heading": heading,
                                  "excerpt": (item["excerpt"] or "")[:200] or None}],
            "law_references": refs,
            "remediation_actions": [{"action_type": "rewrite_clause" if vague else "add_clause",
                                     "description": el.fix_fr, "priority": 1}],
            "business_consequence": el.consequence_fr,
            "source": "rule_engine",
        })
    return findings


def check_contract(clauses: List[Any], category: Optional[str]) -> tuple[Optional[Dict[str, Any]], List[Dict[str, Any]]]:
    """The checklist and its findings for a contract, or (None, []) when no
    template covers its kind."""
    text = "\n".join(f"{c.heading or ''} {c.text}" for c in clauses)
    template = template_for(text, category)
    if not template:
        return None, []
    checklist = evaluate_checklist(clauses, template)
    return checklist, checklist_findings(checklist, template, clauses)


# ============= Drafting from a template (#30) =============

class FieldError(BaseModel):
    key: str
    message: str
    article_id: Optional[str] = None
    quote: Optional[str] = None


def _as_number(v: Any) -> Optional[float]:
    try:
        return float(str(v).replace(",", ".").replace(" ", ""))
    except (TypeError, ValueError):
        return None


def validate_values(template: ContractTemplate, values: Dict[str, Any]) -> List[FieldError]:
    """Form-level checks in code, before anything is generated (FR-DRAFT-03):
    a value the law forbids is refused with its article."""
    errors: List[FieldError] = []
    for f in template.fields:
        v = values.get(f.key, f.default)
        if f.required and (v is None or str(v).strip() == ""):
            errors.append(FieldError(key=f.key, message=f"{f.label_fr} est obligatoire."))
            continue
        if v is None or str(v).strip() == "":
            continue
        if f.type == "number" and _as_number(v) is None:
            errors.append(FieldError(key=f.key, message=f"{f.label_fr} doit être un nombre."))
        elif f.type == "date":
            try:
                date.fromisoformat(str(v)[:10])
            except ValueError:
                errors.append(FieldError(key=f.key, message=f"{f.label_fr} doit être une date (AAAA-MM-JJ)."))
        elif f.type == "select" and f.options and v not in f.options:
            errors.append(FieldError(key=f.key, message=f"{f.label_fr} : valeur non prévue."))
        if f.limit and f.type == "number" and _as_number(v) is not None:
            n = _as_number(v)
            if (f.limit.max is not None and n > f.limit.max) or (f.limit.min is not None and n < f.limit.min):
                bound = f.limit.max if f.limit.max is not None and n > f.limit.max else f.limit.min
                errors.append(FieldError(
                    key=f.key, message=f"{f.label_fr} : la loi fixe une limite de {bound:g}.",
                    article_id=f.limit.article_id, quote=f.limit.quote,
                ))
    for a, b in (("date_debut", "date_fin"),):
        if values.get(a) and values.get(b) and str(values[b]) <= str(values[a]):
            errors.append(FieldError(key=b, message="La date de fin doit suivre la date de début."))
    return errors


def _display(f: TemplateField, v: Any) -> str:
    if f.type == "date":
        return datetime.fromisoformat(str(v)[:10]).strftime("%d/%m/%Y")
    if f.type == "number":
        n = _as_number(v)
        if n is not None and n == int(n):
            return f"{int(n):,}".replace(",", " ") if n >= 10000 else str(int(n))
        return str(v)
    return str(v)


def render(template: ContractTemplate, values: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Deterministic fill of every skeleton: no generation, so no clause can
    be invented. Each clause keeps the elements and articles it rests on."""
    shown = {f.key: _display(f, values.get(f.key, f.default)) for f in template.fields
             if values.get(f.key, f.default) not in (None, "")}
    clauses = []
    for c in template.clauses:
        text = _PLACEHOLDER.sub(lambda m: shown.get(m.group(1), f"[{m.group(1)}]"), c.text)
        refs = template.element_articles(c.elements) + c.articles
        seen, articles = set(), []
        for r in refs:
            if r.article_id not in seen:
                seen.add(r.article_id)
                articles.append({"article_id": r.article_id, "law_id": r.law_id, "number": r.number})
        clauses.append({"clause_id": c.id, "heading": c.heading, "text": text, "level": 1,
                        "elements": c.elements, "articles": articles})
    return clauses


def contract_title(template: ContractTemplate, values: Dict[str, Any]) -> str:
    who = values.get("salarie") or values.get("sous_traitant") or ""
    return f"{template.title_fr} — {who}".strip(" —")

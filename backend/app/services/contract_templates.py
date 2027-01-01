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
# An optional passage: dropped, with its words, when one of its fields is empty.
_OPTIONAL = re.compile(r"\[\[(.+?)\]\]", re.S)
_HEADING_NUMBER = re.compile(r"^Article \d+\s*—\s*")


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
    # What a breach means, in plain words: the finding the drafted contract gets.
    severity: Literal["critical", "high", "medium", "low"] = "high"
    title_fr: Optional[str] = None
    description_fr: Optional[str] = None
    consequence_fr: Optional[str] = None
    fix_fr: Optional[str] = None


class TemplateField(BaseModel):
    key: str
    label_fr: str
    type: Literal["text", "textarea", "date", "number", "select"] = "text"
    required: bool = True
    default: Any = None
    options: List[str] = []
    limit: Optional[FieldLimit] = None
    hint_fr: Optional[str] = None
    # For a lawyer's act (kind: act): the Arabic label, the question the
    # lawyer asks the client when the value is missing, and how the meeting
    # transcript highlights it.
    label_ar: Optional[str] = None
    ask_fr: Optional[str] = None
    mark: Literal["party", "date", "amount", "place", "claim", "fact", "reference"] = "fact"
    # Articles that require this value, beyond its limit and its elements.
    articles: List[ArticleRef] = []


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
    # The form fields that carry this element: where the form shows it.
    fields: List[str] = []
    # How the template repairs its own clause, without a model: a corrected
    # wording (placeholders from the contract's values) and/or values to use.
    fix_text: Optional[str] = None
    fix_values: Dict[str, Any] = {}


class Example(BaseModel):
    """A worked fill of the form: one that passes, one with the usual mistakes."""
    label_fr: str
    description_fr: Optional[str] = None
    values: Dict[str, Any]


class ClauseSkeleton(BaseModel):
    id: str
    heading: str
    text: str
    elements: List[str] = []
    articles: List[ArticleRef] = []


# Placeholders an act may use that the server fills, never the client's facts.
ACT_SYSTEM_PLACEHOLDERS = {"lawyer_name", "today", "case_type_label"}


class ContractTemplate(BaseModel):
    template_id: str
    # contract: drafted and checked by Dirham (detected in uploads, checked
    # against its elements). act: a lawyer's procedural document (mise en
    # demeure, requête…), filled from a case (Dirham Avocat), never detected.
    kind: Literal["contract", "act"] = "contract"
    version: int = 1
    title_fr: str
    title_ar: Optional[str] = None
    description_fr: Optional[str] = None
    category: str
    law_domain: str
    detect_any: List[str] = []
    # When set, the text must also contain one of these: "le sous-traitant"
    # is a data processor in a DPA, and only a works context makes it BTP.
    detect_context: List[str] = []
    fields: List[TemplateField]
    elements: List[Element] = []
    clauses: List[ClauseSkeleton]
    examples: Dict[str, Example] = {}

    @model_validator(mode="after")
    def _consistent(self):
        if self.kind == "contract" and not self.detect_any:
            raise ValueError(f"{self.template_id}: a contract template needs detect_any")
        keys = {f.key for f in self.fields} | (ACT_SYSTEM_PLACEHOLDERS if self.kind == "act" else set())
        ids = {e.id for e in self.elements}
        for c in self.clauses:
            unknown = set(_PLACEHOLDER.findall(c.text)) - keys
            if unknown:
                raise ValueError(f"{self.template_id} clause {c.id}: unknown placeholders {sorted(unknown)}")
            if set(c.elements) - ids:
                raise ValueError(f"{self.template_id} clause {c.id}: unknown elements {sorted(set(c.elements) - ids)}")
        for e in self.elements:
            if set(e.fields) - keys:
                raise ValueError(f"{self.template_id} element {e.id}: unknown fields {sorted(set(e.fields) - keys)}")
        for name, ex in self.examples.items():
            if set(ex.values) - keys:
                raise ValueError(f"{self.template_id} example {name}: unknown fields {sorted(set(ex.values) - keys)}")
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


def contract_templates() -> Dict[str, ContractTemplate]:
    return {k: t for k, t in load_templates().items() if t.kind == "contract"}


def act_templates() -> Dict[str, ContractTemplate]:
    return {k: t for k, t in load_templates().items() if t.kind == "act"}


def get_template(template_id: str) -> Optional[ContractTemplate]:
    return load_templates().get(template_id)


# ============= Checking a contract (#10) =============

def template_for(text: str, category: Optional[str]) -> Optional[ContractTemplate]:
    """The template whose kind of contract this is, if any. A template of the
    contract's own category wins; the classifier can mislabel a subcontract
    as Commercial, so a text match alone is the fallback."""
    norm = normalize(text)
    matches = [t for t in load_templates().values()
               if t.kind == "contract" and any(normalize(k) in norm for k in t.detect_any)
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
    """ComplianceFinding-shaped dicts for each element not satisfied
    (elements still `pending` on an unfinished form are left out)."""
    by_id = {e.id: e for e in template.elements}
    first = clauses[0] if clauses else None
    findings = []
    for item in checklist["items"]:
        if item["status"] in ("present", "pending"):
            continue
        el = by_id[item["element_id"]]
        vague = item["status"] == "vague"
        refs = [{"article_id": el.article.article_id, "quote": el.article.quote}]
        if el.consequence:
            refs.append({"article_id": el.consequence.article_id, "quote": el.consequence.quote})
        # A missing mention sits on the clause that should hold it, when the
        # contract has one (a drafted contract keeps the template's headings).
        home = {_HEADING_NUMBER.sub("", c.heading) for c in template.clauses if el.id in c.elements}
        holder = next((c for c in clauses if _HEADING_NUMBER.sub("", c.heading or "") in home), None) or first
        clause_id = item["clause_id"] or (str(holder.clause_id) if holder else "0")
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


def _value(f: TemplateField, values: Dict[str, Any]) -> Any:
    return values.get(f.key, f.default)


def _filled(f: TemplateField, values: Dict[str, Any]) -> bool:
    v = _value(f, values)
    return v is not None and str(v).strip() != ""


def validate_values(template: ContractTemplate, values: Dict[str, Any]) -> List[FieldError]:
    """What stops a contract from being created: a required value left
    empty, or one that is not a date, a number or an offered option.

    A value the law forbids does not block: the contract can be written, and
    it comes out with a finding citing the article (`limit_findings`), so a
    bad draft is shown for what it is rather than hidden behind the form."""
    errors: List[FieldError] = []
    for f in template.fields:
        v = _value(f, values)
        if not _filled(f, values):
            if f.required:
                errors.append(FieldError(key=f.key, message=f"{f.label_fr} est obligatoire."))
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
    return str(v).strip()


def _segments(text: str, shown: Dict[str, str]) -> List[Dict[str, Any]]:
    """The clause as literal text and field values, in order. An optional
    passage whose fields are not all filled is left out entirely."""
    out: List[Dict[str, Any]] = []

    def add(piece: str):
        for i, part in enumerate(_PLACEHOLDER.split(piece)):
            if i % 2:
                out.append({"field": part, "value": shown.get(part)})
            elif part:
                if out and "text" in out[-1]:
                    out[-1]["text"] += part
                else:
                    out.append({"text": part})

    for i, part in enumerate(_OPTIONAL.split(text)):
        if i % 2 and not all(k in shown for k in _PLACEHOLDER.findall(part)):
            continue
        add(part)
    return out


def render(template: ContractTemplate, values: Dict[str, Any], include_omitted: bool = False) -> List[Dict[str, Any]]:
    """Deterministic fill of every skeleton: no generation, so no clause can
    be invented. Each clause keeps the elements and articles it rests on.

    A clause made only of an optional passage disappears when its fields are
    empty (no penalty rate, no penalty clause), and the remaining clauses are
    renumbered. `include_omitted` keeps such clauses, marked, for the form's
    preview to show what is missing."""
    shown = {f.key: _display(f, _value(f, values)) for f in template.fields if _filled(f, values)}
    clauses, n = [], 0
    for c in template.clauses:
        segments = _segments(c.text, shown)
        text = "".join(s["text"] if "text" in s else (s["value"] or f"[{s['field']}]") for s in segments).strip()
        title = _HEADING_NUMBER.sub("", c.heading)
        refs = template.element_articles(c.elements) + c.articles
        seen, articles = set(), []
        for r in refs:
            if r.article_id not in seen:
                seen.add(r.article_id)
                articles.append({"article_id": r.article_id, "law_id": r.law_id, "number": r.number})
        base = {"template_clause": c.id, "elements": c.elements, "articles": articles,
                "fields": sorted(set(_PLACEHOLDER.findall(c.text)))}
        if not text:
            if include_omitted:
                clauses.append({"clause_id": None, "heading": title, "text": "", "segments": [], "level": 1,
                                "omitted": True, **base})
            continue
        n += 1
        clauses.append({"clause_id": str(n), "heading": f"Article {n} — {title}", "text": text,
                        "segments": segments, "level": 1, "omitted": False, **base})
    return clauses


class _Clause(BaseModel):
    clause_id: str
    heading: Optional[str] = None
    text: str


def _as_clauses(rendered: List[Dict[str, Any]]) -> List[_Clause]:
    return [_Clause(clause_id=c["clause_id"], heading=c["heading"], text=c["text"])
            for c in rendered if not c.get("omitted")]


def limit_findings(template: ContractTemplate, values: Dict[str, Any], rendered: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """One finding per value beyond a limit the law sets, citing its article
    word for word. Plain arithmetic: the same answer every time."""
    findings = []
    for f in template.fields:
        lim = f.limit
        n = _as_number(_value(f, values)) if f.type == "number" and _filled(f, values) else None
        if not lim or n is None:
            continue
        over = lim.max is not None and n > lim.max
        under = lim.min is not None and n < lim.min
        if not (over or under):
            continue
        bound = lim.max if over else lim.min
        clause = next((c for c in rendered if f.key in c["fields"] and not c.get("omitted")), None)
        fmt = {"value": f"{n:g}", "bound": f"{bound:g}"}
        findings.append({
            "finding_id": f"LIM-{template.template_id}-{f.key}",
            "finding_type": "legal_risk",
            "domain": "legal",
            "severity": lim.severity,
            "impact": "significant" if lim.severity in ("critical", "high") else "moderate",
            "confidence_score": 1.0,
            "title": (lim.title_fr or "{label} : au-delà de la limite légale").format(label=f.label_fr, **fmt),
            "description": (lim.description_fr or f"La valeur saisie ({{value}}) dépasse la limite de {{bound}} fixée par la loi.").format(**fmt),
            "affected_clauses": [{"clause_id": clause["clause_id"] if clause else "0",
                                  "heading": clause["heading"] if clause else None,
                                  "excerpt": clause["text"][:200] if clause else None}],
            "law_references": [{"article_id": lim.article_id, "quote": lim.quote}],
            "remediation_actions": [{"action_type": "amend_clause", "priority": 1,
                                     "description": (lim.fix_fr or f"Ramener la valeur à {{bound}} au plus.").format(**fmt)}],
            "business_consequence": lim.consequence_fr,
            "source": "rule_engine",
        })
    return findings


def field_articles(template: ContractTemplate, f: TemplateField) -> List[Dict[str, Any]]:
    """The articles that require this value: its legal limit, the mandatory
    elements it fills, and any it names itself."""
    refs: List[ArticleRef] = []
    if f.limit:
        refs.append(f.limit)
    refs += [e.article for e in template.elements if f.key in e.fields]
    refs += f.articles
    seen, out = set(), []
    for r in refs:
        if r.article_id not in seen:
            seen.add(r.article_id)
            out.append({"article_id": r.article_id, "quote": r.quote})
    return out


def assess(template: ContractTemplate, values: Dict[str, Any]) -> Dict[str, Any]:
    """Everything the form shows as it is filled, computed by the same rules
    that check the created contract: the clauses, each mandatory element's
    state, the findings the contract would get, and where they sit in the form.

    While a required field is still empty, an element that is missing is
    `pending` rather than `missing`: the form is not done, so absences are not
    reported yet. Values beyond a legal limit and vague wording show at once."""
    rendered = render(template, values, include_omitted=True)
    clauses = _as_clauses(rendered)
    checklist = evaluate_checklist(clauses, template)
    by_field = {f.key: f for f in template.fields}
    form_complete = all(_filled(f, values) for f in template.fields if f.required)
    for item in checklist["items"]:
        el = next(e for e in template.elements if e.id == item["element_id"])
        own_required_empty = any(by_field[k].required and not _filled(by_field[k], values) for k in el.fields)
        if own_required_empty or (item["status"] == "missing" and not form_complete):
            item["status"] = "pending"
        item["fields"] = el.fields
    checklist["present"] = sum(1 for i in checklist["items"] if i["status"] == "present")
    findings = checklist_findings(checklist, template, clauses) + limit_findings(template, values, rendered)

    warnings = []
    for fd in findings:
        if fd["finding_id"].startswith("LIM-"):
            keys = [k for k in by_field if fd["finding_id"] == f"LIM-{template.template_id}-{k}"]
        else:
            el = next(e for e in template.elements if fd["finding_id"] == f"CHK-{template.template_id}-{e.id}")
            empty = [k for k in el.fields if not _filled(by_field[k], values)]
            keys = empty or el.fields
        ref = fd["law_references"][0]
        for k in keys:
            warnings.append({"key": k, "finding_id": fd["finding_id"], "severity": fd["severity"],
                             "title": fd["title"], "message": fd["description"],
                             "consequence": fd.get("business_consequence"),
                             "article_id": ref["article_id"], "quote": ref["quote"]})
    errors = [e.model_dump() for e in validate_values(template, values) if _filled(by_field[e.key], values)]
    return {"clauses": rendered, "checklist": checklist, "findings": findings, "warnings": warnings,
            "errors": errors, "complete": form_complete}


def contract_title(template: ContractTemplate, values: Dict[str, Any]) -> str:
    who = values.get("salarie") or values.get("sous_traitant") or ""
    return f"{template.title_fr} — {who}".strip(" —")


# ============= The law the form shows (hover text) =============

@lru_cache(maxsize=1)
def _law_files() -> Dict[str, Any]:
    from app.services.law_library import load_law_file
    return {law.law_id: law for law in (load_law_file(p) for p in sorted((TEMPLATES_DIR.parent / "dz").glob("*.yaml")))}


def _all_refs(template: ContractTemplate) -> List[ArticleRef]:
    refs: List[ArticleRef] = []
    for e in template.elements:
        refs.append(e.article)
        if e.consequence:
            refs.append(e.consequence)
    for f in template.fields:
        if f.limit:
            refs.append(f.limit)
        refs += f.articles
    for c in template.clauses:
        refs += c.articles
    return refs


def article_texts(template: ContractTemplate, max_chars: int = 900) -> Dict[str, Dict[str, Any]]:
    """The text of every article the template cites, as stored in the law
    library (copied from the JO), for the form's hover cards. A long article
    is cut around its quoted passage."""
    out: Dict[str, Dict[str, Any]] = {}
    laws = _law_files()
    for ref in _all_refs(template):
        if ref.article_id in out:
            continue
        law = laws.get(ref.law_id)
        art = next((a for a in law.articles if a.number == ref.number), None) if law else None
        if not art:
            continue
        text = (art.text_fr or art.text_ar or "").strip()
        # Quoted in Arabic: the card shows the version the quote is in.
        if ref.quote and art.text_ar and normalize(ref.quote) in normalize(art.text_ar):
            text = art.text_ar.strip()
        if len(text) > max_chars:
            at = normalize(text).find(normalize(ref.quote)) if ref.quote else -1
            start = max(0, min(at - 200, len(text) - max_chars)) if at >= 0 else 0
            text = ("… " if start else "") + text[start:start + max_chars].strip() + " …"
        out[ref.article_id] = {"article_id": ref.article_id, "law_title": law.title_fr,
                               "number": ref.number, "text": text, "note": art.reading_note}
    return out


# ============= The template's own check, stored on the contract =============

def rule_check_result(template: ContractTemplate, findings: List[Dict[str, Any]], checklist: Dict[str, Any],
                      ai_review: bool) -> Dict[str, Any]:
    """The compliance fields of a contract drafted from a template, from the
    template's rules alone: mandatory elements and legal limits. They run in
    code in milliseconds, so the result is on the contract when it opens.

    The score and recommendation come from the findings exactly as the full
    check computes them (#44). The summary says what was checked, and that
    the AI review did not run (or is running), so nobody reads a rule check
    for the full review."""
    from app.services.compliance_check import ComplianceFinding
    from app.services.compliance_score import SCORE_VERSION, count_severities, recommend, score_findings

    objs = [ComplianceFinding(**f) for f in findings]
    counts = count_severities(objs)
    score = score_findings(objs)
    if not objs:
        summary = ("Toutes les mentions obligatoires sont présentes et aucune valeur ne dépasse une limite légale.")
    else:
        summary = (f"{len(objs)} point(s) à corriger, dont {counts.blocking} important(s) : "
                   + " ; ".join(f.title for f in objs) + ".")
    summary += (f" Contrôle fait par les règles du modèle « {template.title_fr} » "
                f"({checklist['present']}/{checklist['total']} mentions obligatoires).")
    summary += (" L'analyse IA est en cours." if ai_review else " L'analyse IA n'a pas été lancée.")
    used: Dict[str, set] = {}
    for f in objs:
        for ref in f.law_references or []:
            used.setdefault(ref.article_id, set()).update(c.clause_id for c in f.affected_clauses)
    return {
        "risks": [f.model_dump(mode="json") for f in objs],
        "compliance_score": score,
        "compliance_score_version": SCORE_VERSION,
        "recommendation": recommend(score, counts, failed_checks=0, rule_findings=len(objs)),
        "executive_summary": summary,
        "required_actions": [f.title for f in objs
                             if str(getattr(f.severity, "value", f.severity)) in ("critical", "high")][:10],
        "failed_checks": [],
        "law_check": {
            "scope": "template",
            # Not "checklist": that key is the legal review agents' report (FR-LAW-15).
            "template_checklist": checklist,
            "rule_findings": len(objs),
            "used": [{"article_id": a, "role": "cited", "clause_ids": sorted(c), "replaced": False}
                     for a, c in used.items()],
            "skipped": None,
            "failed": None,
        },
        "policy_check": {"selected": 0, "citations_removed": 0},
    }


# ============= Repairing a drafted clause, from the template (#30) =============

def propose_fix(template: ContractTemplate, values: Dict[str, Any], clause_heading: str,
                findings: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """A rewrite of one clause of a contract drafted from `template`, for the
    template's own findings on it (CHK-/LIM-), built from the template rather
    than generated: the compliant wording the form would have produced.
    None when the template has no repair for these findings."""
    title = _HEADING_NUMBER.sub("", clause_heading or "")
    skeleton = next((c for c in template.clauses if _HEADING_NUMBER.sub("", c.heading) == title), None)
    if not skeleton:
        return None
    by_field = {f.key: f for f in template.fields}
    new_values, text, addressed, reasons = dict(values), skeleton.text, [], []
    for fd in findings:
        fid = fd.get("finding_id") or ""
        for f in template.fields:
            if fid == f"LIM-{template.template_id}-{f.key}" and f.limit and f.key in _PLACEHOLDER.findall(skeleton.text):
                lim, default = f.limit, _as_number(f.default)
                ok = default is not None and (lim.max is None or default <= lim.max) and (lim.min is None or default >= lim.min)
                new_values[f.key] = f.default if ok else (lim.max if lim.max is not None else lim.min)
                addressed.append(fid)
                reasons.append((lim.fix_fr or "").format(value="", bound=f"{lim.max if lim.max is not None else lim.min:g}"))
        for el in template.elements:
            if fid == f"CHK-{template.template_id}-{el.id}" and el.id in skeleton.elements and (el.fix_text or el.fix_values):
                if el.fix_text:
                    text = el.fix_text
                new_values.update(el.fix_values)
                addressed.append(fid)
                reasons.append(el.fix_fr)
    if not addressed:
        return None
    shown = {f.key: _display(f, _value(f, new_values)) for f in template.fields if _filled(f, new_values)}
    rendered = "".join(s["text"] if "text" in s else (s["value"] or f"[{s['field']}]")
                       for s in _segments(text, shown)).strip()
    return {"text": rendered,
            "rationale": " ".join(r for r in reasons if r) + f" Rédaction reprise du modèle « {template.title_fr} », sans IA.",
            "addressed_finding_ids": addressed}

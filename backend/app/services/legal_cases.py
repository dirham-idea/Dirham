"""Dirham Lawyer: from the first meeting with a client to an opened case.

The model only reads the intake note: it proposes a case type and the facts
it finds, each with the exact words it read them from. Code finds those words
in the note (a quote that is not there is dropped and counted), so every
highlight points at real text. Documents are the case's YAML templates
(law_corpus/templates, kind: act) filled with the confirmed facts, in code; a missing fact stays a visible
"[à compléter : …]" marker, never an invented value.
"""
import calendar
import re
import time
from datetime import date, datetime, timezone
from typing import Optional

from agno.agent import Agent
from pydantic import BaseModel, Field

from app.config import settings
from app.logger import logger
from app.models.documentUploaded import ContractDocument, ContractStatus, StageState, StageStatus
from app.models.legal_case import CaseStatus, Highlight, LegalCase
from app.models.project import ContractRole, Project
from app.services import contract_templates as ct
from app.services import legal_case_catalog as cat
from app.services.contract_templates import TemplateField
from app.services.llm import agent_model_kwargs, classify_llm_error, structured_content

HIGHLIGHT_KINDS = ("party", "date", "amount", "place", "claim", "fact", "reference")


# ---------------------------------------------------------------- locating

def locate(text: str, quote: str, taken: list[tuple[int, int]]) -> Optional[tuple[int, int]]:
    """Where `quote` is in `text`, ignoring case and spacing, skipping spans
    already highlighted. None when the words are not there."""
    words = (quote or "").split()
    if not words:
        return None
    pattern = re.compile(r"\s+".join(re.escape(w) for w in words), re.IGNORECASE)
    for m in pattern.finditer(text):
        if not any(m.start() < e and s < m.end() for s, e in taken):
            return m.start(), m.end()
    return None


def place_highlights(text: str, items: list[dict], field_kinds: dict[str, str]) -> tuple[list[Highlight], int]:
    """The model's items as highlights on `text`. Returns (highlights, dropped).
    A point that fills a known field takes that field's kind: on Brev the
    model labeled every point "fact", which hid the parties, dates and amounts."""
    out: list[Highlight] = []
    taken: list[tuple[int, int]] = []
    dropped = 0
    for item in items:
        span = locate(text, item.get("quote") or "", taken)
        if not span:
            dropped += 1
            continue
        taken.append(span)
        key = item.get("field") if item.get("field") in field_kinds else None
        kind = field_kinds[key] if key else item.get("kind") if item.get("kind") in HIGHLIGHT_KINDS else "fact"
        value = (item.get("value") or "").strip() or text[span[0]:span[1]]
        out.append(Highlight(start=span[0], end=span[1], kind=kind, field=key, value=value, label=item.get("label")))
    out.sort(key=lambda h: h.start)
    return out, dropped


def merge_fields(current: dict[str, str], highlights: list[Highlight]) -> dict[str, str]:
    """Fills only the fields the lawyer has not filled: their edits win."""
    merged = dict(current)
    for h in highlights:
        if h.field and h.value and not merged.get(h.field):
            merged[h.field] = h.value
    return merged


# ---------------------------------------------------------------- documents

def system_values(case_type: Optional[cat.CaseType], lawyer_name: str, today: date) -> dict[str, str]:
    return {
        "lawyer_name": lawyer_name,
        "today": today.strftime("%d/%m/%Y"),
        "case_type_label": case_type.label if case_type else "",
    }


def _shown(f: TemplateField, raw: str) -> str:
    """A value as the document prints it: dates as dd/mm/yyyy, amounts with
    spaced thousands. A value that is not what the field expects (a date the
    client gave as "mi-juin") is printed as the lawyer wrote it."""
    try:
        return ct._display(f, raw)
    except (TypeError, ValueError):
        return raw


def render_document(template: ct.ContractTemplate, values: dict[str, str]) -> dict:
    """The template filled with `values`, in code. A missing value is a
    visible "[à compléter : label]" marker and is listed in `missing`; an
    optional passage ([[…]]) whose values are missing is left out."""
    fields = {f.key: f for f in template.fields}
    shown = {k: v.strip() for k, v in values.items() if isinstance(v, str) and v.strip()}
    shown = {k: _shown(fields[k], v) if k in fields else v for k, v in shown.items()}
    missing: list[str] = []
    sections = []
    for c in template.clauses:
        parts = []
        for seg in ct._segments(c.text, shown):
            if "text" in seg:
                parts.append(seg["text"])
            elif seg["value"]:
                parts.append(seg["value"])
            else:
                key = seg["field"]
                if key not in missing:
                    missing.append(key)
                label = fields[key].label_fr if key in fields else key
                parts.append(f"[à compléter : {label}]")
        sections.append({"heading": c.heading, "text": "".join(parts).strip()})
    return {"template_id": template.template_id, "title": template.title_fr, "title_ar": template.title_ar,
            "sections": sections, "missing": missing}


def parse_date(raw: Optional[str]) -> Optional[date]:
    raw = (raw or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def compute_deadlines(case_type: Optional[cat.CaseType], values: dict[str, str], today: date) -> list[dict]:
    out = []
    for d in case_type.deadlines if case_type else ():
        start = parse_date(values.get(d.from_field))
        due = None
        if start:
            due = add_months(start, d.months)
            due = date.fromordinal(due.toordinal() + d.days)
        out.append({
            "deadline_id": d.id, "label": d.label, "from_field": d.from_field,
            "basis": d.basis, "verified": d.verified,
            "due_date": due.isoformat() if due else None,
            "days_left": (due - today).days if due else None,
        })
    return out


def missing_required(case: LegalCase) -> list[str]:
    case_type = cat.get_case_type(case.case_type)
    values = {**case.fields, "client_name": case.client_name}
    out = [] if case_type else ["case_type"]
    return out + [f.key for f in cat.fields_for(case_type) if f.required and not (values.get(f.key) or "").strip()]


def to_ask(case: LegalCase) -> list[dict]:
    """The facts still missing, each with the question to ask the client and
    the documents waiting on it: required ones first."""
    case_type = cat.get_case_type(case.case_type)
    values = {**case.fields, "client_name": case.client_name}
    titles = {t.template_id: t.title_fr for t in cat.templates_for(case_type)}
    out = [
        {"key": f.key, "label": f.label, "label_ar": f.label_ar, "question": f.question,
         "required": f.required, "documents": [titles[d] for d in f.documents]}
        for f in cat.fields_for(case_type) if not (values.get(f.key) or "").strip()
    ]
    return sorted(out, key=lambda x: not x["required"])


def preview(case: LegalCase, lawyer_name: str, today: Optional[date] = None) -> dict:
    """Everything opening the case would produce, without saving anything."""
    today = today or datetime.now(timezone.utc).date()
    case_type = cat.get_case_type(case.case_type)
    values = {**case.fields, "client_name": case.client_name, **system_values(case_type, lawyer_name, today)}
    return {
        "case_type": case.case_type,
        "prerequisite": case_type.prerequisite if case_type else None,
        "missing_required": missing_required(case),
        "to_ask": to_ask(case),
        "documents": [render_document(t, values) for t in cat.templates_for(case_type)],
        "deadlines": compute_deadlines(case_type, values, today),
    }


async def open_case(case: LegalCase, user_id: str, lawyer_name: str) -> tuple[Project, list[ContractDocument]]:
    """Creates the chantier (client = the case's client) and its documents."""
    case_type = cat.get_case_type(case.case_type)
    result = preview(case, lawyer_name)
    opponent = case.fields.get("opponent_name") or "?"
    try:
        amount = float(re.sub(r"[^\d.]", "", case.fields.get("amount_claimed") or "") or 0)
    except ValueError:
        amount = 0.0
    now = datetime.now(timezone.utc)
    project = Project(
        org_id=case.org_id,
        reference=f"AFF-{now:%Y}-{str(case.id)[-6:].upper()}",
        name=f"{case.client_name} c/ {opponent}",
        client=case.client_name,
        contract_amount=amount,
        created_by=user_id,
    )
    await project.insert()

    docs = []
    for rendered in result["documents"]:
        clauses = [{"clause_id": str(i + 1), "heading": s["heading"], "text": s["text"], "level": 1}
                   for i, s in enumerate(rendered["sections"])]
        doc = ContractDocument(
            file_name=f"{rendered['title']} — {case.client_name}",
            file_id=f"case-template:{rendered['template_id']}",
            category=case_type.law_domain if case_type else None,
            clauses=clauses,
            content="\n\n".join(f"{c['heading']}\n{c['text']}" for c in clauses),
            org_id=case.org_id,
            created_by=user_id,
            source="case_template",
            template={"template_id": rendered["template_id"], "case_id": str(case.id),
                      "missing": rendered["missing"]},
            extraction=StageState(status=StageStatus.DONE, updated_at=now),
            extraction_method="template",
            extraction_coverage=1.0,
            status=ContractStatus.DRAFT,
            project_id=str(project.id),
            project_role=ContractRole.CASE_DOCUMENT.value,
            counterparty=opponent if opponent != "?" else None,
        )
        await doc.insert()
        docs.append(doc)

    case.status = CaseStatus.OPENED
    case.project_id = str(project.id)
    case.document_ids = [str(d.id) for d in docs]
    case.opened_at = case.updated_at = now
    await case.save()
    return project, docs


# ---------------------------------------------------------------- agent

class IntakeItem(BaseModel):
    kind: str = Field(description="party | date | amount | place | claim | fact | reference")
    field: Optional[str] = Field(None, description="The field key this fact fills, from the list given, or null")
    quote: str = Field(description="The exact words of the note, copied character for character")
    value: Optional[str] = Field(None, description="The fact, normalized: dates as YYYY-MM-DD, amounts as digits")
    label: Optional[str] = None


class IntakeReading(BaseModel):
    case_type: Optional[str] = None
    items: list[IntakeItem] = Field(default_factory=list)


def _instructions() -> list[str]:
    types = "; ".join(f"{c.slug} ({c.label}: {c.description})" for c in cat.case_types().values())
    # The facts to look for are the fields of the case documents' templates.
    fields: dict[str, cat.CaseField] = {}
    for c in [None, *cat.case_types().values()]:
        for f in cat.fields_for(c):
            fields.setdefault(f.key, f)
    lines = "\n".join(f"- {f.key}: {f.label} ({f.type}). {f.question}" for f in fields.values())
    return [
        "You read the transcript of a lawyer's first meeting with a client, in Arabic, French, Darija or English.",
        "You never give legal advice and never judge the case. You only point at what was said.",
        f"case_type: the one that fits best, among: {types}. Null if none fits.",
        "items: every important point: the parties, dates, amounts, places, what the client asks for, key facts, references (case numbers, decisions).",
        "For each item, quote: the exact words of the transcript, copied character for character, as short as possible (a few words).",
        f"field: the key of the document field this item fills, else null. The fields:\n{lines}",
        "value: the field's value, in French, ready to print in a legal document: dates as YYYY-MM-DD when the day is known, numbers as plain digits, names and places as said. For facts_summary and client_request, write one or two plain sentences from what was said; quote the passage they come from.",
        "Never invent a fact that was not said. Leave a field out rather than guess.",
    ]


def read_intake(text: str) -> IntakeReading:
    """Blocking agent call; run it with asyncio.to_thread."""
    agent = Agent(
        name="IntakeReader",
        **agent_model_kwargs("primary", settings.LLM_REASONING_INTAKE),
        instructions=_instructions(),
        stream=False,
        output_schema=IntakeReading,
    )
    started = time.monotonic()
    try:
        response = agent.run(text)
    except Exception as e:
        logger.error(f"[IntakeReader] failed after {time.monotonic() - started:.1f}s: {e}")
        raise classify_llm_error(e) from e
    reading: IntakeReading = structured_content(response, IntakeReading, "IntakeReader")
    logger.info(f"[IntakeReader] {time.monotonic() - started:.1f}s items={len(reading.items)} type={reading.case_type}")
    return reading


def apply_reading(case: LegalCase, reading: IntakeReading) -> LegalCase:
    """Puts a verified reading on the case (in memory)."""
    suggested = reading.case_type if cat.get_case_type(reading.case_type) else None
    case_type = cat.get_case_type(case.case_type or suggested)
    kinds = {f.key: f.kind for f in cat.fields_for(case_type)}
    highlights, dropped = place_highlights(case.intake_text, [i.model_dump() for i in reading.items], kinds)
    case.highlights = highlights
    case.fields = merge_fields(case.fields, highlights)
    if not case.case_type and suggested:
        case.case_type = suggested
    if case.fields.get("client_name") and not case.client_name:
        case.client_name = case.fields["client_name"]
    case.analysis.suggested_case_type = suggested
    case.analysis.dropped = dropped
    return case

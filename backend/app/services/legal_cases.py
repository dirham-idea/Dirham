"""Dirham Lawyer: from the first meeting with a client to an opened case.

The model only reads the intake note: it proposes a case type and the facts
it finds, each with the exact words it read them from. Code finds those words
in the note (a quote that is not there is dropped and counted), so every
highlight points at real text. Documents are the catalog's fixed templates
filled with the confirmed facts, in code; a missing fact stays a visible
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
from app.services import legal_case_catalog as cat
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

_PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")


def _labels(case_type: Optional[cat.CaseType]) -> dict[str, str]:
    return {f.key: f.label for f in cat.fields_for(case_type)}


def system_values(case_type: Optional[cat.CaseType], lawyer_name: str, city: Optional[str], today: date) -> dict[str, str]:
    return {
        "lawyer_name": lawyer_name,
        "city": city or "",
        "today": today.strftime("%d/%m/%Y"),
        "case_type_label": case_type.label if case_type else "",
    }


def render_document(template: cat.DocumentTemplate, values: dict[str, str], labels: dict[str, str]) -> dict:
    """The template filled with `values`; each missing value is a marker the
    lawyer sees and fills, and is listed in `missing`."""
    missing: list[str] = []

    def fill(m: re.Match) -> str:
        key = m.group(1)
        value = (values.get(key) or "").strip()
        if value:
            return value
        if key not in missing:
            missing.append(key)
        return f"[à compléter : {labels.get(key, key)}]"

    sections = [{"heading": s.heading, "text": _PLACEHOLDER.sub(fill, s.text)} for s in template.sections]
    return {"template_id": template.template_id, "title": template.title, "title_ar": template.title_ar,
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
            "deadline_id": d.deadline_id, "label": d.label, "from_field": d.from_field,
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


def preview(case: LegalCase, lawyer_name: str, city: Optional[str] = None, today: Optional[date] = None) -> dict:
    """Everything opening the case would produce, without saving anything."""
    today = today or datetime.now(timezone.utc).date()
    case_type = cat.get_case_type(case.case_type)
    values = {**case.fields, "client_name": case.client_name,
              **system_values(case_type, lawyer_name, city or case.fields.get("city"), today)}
    labels = {**_labels(case_type), "lawyer_name": "Nom de l'avocat", "city": "Ville"}
    return {
        "case_type": case.case_type,
        "prerequisite": case_type.prerequisite if case_type else None,
        "missing_required": missing_required(case),
        "documents": [render_document(cat.TEMPLATES[t], values, labels) for t in cat.documents_for(case_type)],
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
    types = "; ".join(f"{c.slug} ({c.label}: {c.description})" for c in cat.CASE_TYPES.values())
    keys = sorted({f.key for c in [None, *cat.CASE_TYPES.values()] for f in cat.fields_for(c)})
    return [
        "You read a lawyer's notes from a first meeting with a client, in Arabic, French, Darija or English.",
        "You never give legal advice and never judge the case. You only point at what the client said.",
        f"case_type: the one that fits best, among: {types}. Null if none fits.",
        "items: every important point: the parties, dates, amounts, places, what the client asks for, key facts, references (case numbers, decisions).",
        "For each item, quote: the exact words of the notes, copied character for character, as short as possible (a few words).",
        f"field: one of these keys when the item gives its value, else null: {', '.join(keys)}.",
        "value: dates as YYYY-MM-DD when the day is known, amounts as plain digits. Keep names and places as written.",
        "Never invent a fact that is not in the notes.",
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

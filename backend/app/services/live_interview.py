"""Dirham Lawyer, live interview: while the lawyer and the client talk, the
transcript grows sentence by sentence and a reader fills the case's form and
proposes the next questions.

The reader gets the whole transcript (a first meeting is short) and the form
as it stands. It answers with fills, each quoting the words it came from (a
quote that is not in the transcript is dropped), up to two follow-up
questions, and which questions were asked or answered. A field the lawyer
typed is never overwritten. ElevenLabs is reached only from here: the browser
gets single-use tokens or signed URLs, never the API key.
"""
import time
import uuid
from datetime import datetime, timezone
from typing import Optional

import httpx
from agno.agent import Agent
from pydantic import BaseModel, Field

from app import exceptions
from app.config import settings
from app.logger import logger
from app.models.legal_case import LegalCase, LiveQuestion
from app.services import legal_case_catalog as cat
from app.services.llm import agent_model_kwargs, classify_llm_error, structured_content

ELEVENLABS = "https://api.elevenlabs.io"
MAX_AI_QUESTIONS = 2


class LiveFill(BaseModel):
    field: str = Field(description="A field key from the list given")
    value: str = Field(description="The value, in French, ready to print: dates YYYY-MM-DD (or YYYY-MM when the day is unknown), amounts as digits")
    quote: str = Field(description="The exact words of the transcript it comes from, copied character for character, a few words")


class LiveQuestionOut(BaseModel):
    id: Optional[str] = Field(None, description="The id of an existing follow-up question, or null for a new one")
    question: str = Field(description="The question, in French, short")
    status: str = Field(description="open | asked | answered")


class LiveReading(BaseModel):
    case_type: Optional[str] = None
    fills: list[LiveFill] = Field(default_factory=list)
    questions: list[LiveQuestionOut] = Field(default_factory=list)
    asked_fields: list[str] = Field(default_factory=list, description="Keys of missing fields the lawyer has just asked about, not yet answered")
    alerts: list[str] = Field(default_factory=list, description="Short French notes on a procedural step the client has not done, only when said")


def _instructions(case: LegalCase) -> list[str]:
    types = "; ".join(f"{c.slug} ({c.label}: {c.description})" for c in cat.case_types().values())
    case_type = cat.get_case_type(case.case_type)
    fields = cat.fields_for(case_type) if case_type else {
        f.key: f for c in [None, *cat.case_types().values()] for f in cat.fields_for(c)}.values()
    lines = "\n".join(f"- {f.key}: {f.label} ({f.type}). {f.question}" for f in fields)
    prerequisite = f"This case type requires first: {case_type.prerequisite}" if case_type and case_type.prerequisite else ""
    return [
        "You listen to a lawyer's first meeting with a client, live, as a transcript in Algerian Darija, Arabic or French, often mixed.",
        "You never give legal advice. You only fill the form from what was said and propose what the lawyer should ask next.",
        f"case_type: the one that fits best, among: {types}. Null until the conversation makes it clear.",
        f"fills: the form fields the transcript now answers. The fields:\n{lines}",
        "Fill every field the transcript answers, each in its own fill: a date or amount mentioned inside the story still fills its own date or amount field.",
        "Only fill a field from what was said. Values in French. For facts_summary write two or three plain sentences covering everything said so far about what happened, and update it as more is said. For client_request one sentence.",
        "Skip fields the lawyer filled (marked lawyer below). You may update a field you filled before when the client corrects or adds to it.",
        f"questions: the follow-up questions the lawyer should ask that the field list does not already cover (evidence, procedure, what happened next), at most {MAX_AI_QUESTIONS} open at a time. Keep the ids of the existing ones. Mark one asked when the lawyer has asked it, answered when the client has answered it.",
        "asked_fields: keys of empty fields the lawyer has just asked about and the client has not answered yet.",
        f"alerts: {prerequisite or 'none unless a required procedural step is said to be missing'}. Add a short French alert only when the client says this step was not done.",
        "Never invent a fact.",
    ]


def _prompt(case: LegalCase) -> str:
    who = {"lawyer": "Avocat", "client": "Client"}
    transcript = "\n".join(f"{who.get(l.speaker or '', '-')}: {l.text}" for l in case.transcript)
    form = "\n".join(f"- {k} ({case.field_sources.get(k, 'ai')}): {v}" for k, v in case.fields.items() if v) or "(empty)"
    questions = "\n".join(f"- [{q.id}] ({q.status}) {q.question}" for q in case.live_questions) or "(none)"
    today = datetime.now(timezone.utc).date().isoformat()
    return (f"Today: {today} (a date said without a year is the most recent one before today)\n"
            f"Case type: {case.case_type or 'not chosen'}\n\nForm so far:\n{form}\n\n"
            f"Follow-up questions so far:\n{questions}\n\nTranscript:\n{transcript}")


def read_live(case: LegalCase) -> LiveReading:
    """Blocking agent call; run it with asyncio.to_thread."""
    agent = Agent(
        name="LiveInterviewReader",
        **agent_model_kwargs("live", settings.LLM_REASONING_LIVE),
        instructions=_instructions(case),
        stream=False,
        output_schema=LiveReading,
    )
    started = time.monotonic()
    try:
        response = agent.run(_prompt(case))
    except Exception as e:
        logger.error(f"[LiveInterviewReader] failed after {time.monotonic() - started:.1f}s: {e}")
        raise classify_llm_error(e) from e
    reading: LiveReading = structured_content(response, LiveReading, "LiveInterviewReader")
    logger.info(f"[LiveInterviewReader] {time.monotonic() - started:.1f}s fills={len(reading.fills)} q={len(reading.questions)}")
    return reading


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


def apply_live(case: LegalCase, reading: LiveReading) -> LegalCase:
    """Puts a reading on the case (in memory): lawyer-typed fields win, and a
    fill whose quote isn't in the transcript is dropped."""
    heard = _norm(" ".join(l.text for l in case.transcript))
    if not case.case_type and cat.get_case_type(reading.case_type):
        case.analysis.suggested_case_type = reading.case_type
    keys = {f.key for f in cat.fields_for(cat.get_case_type(case.case_type or reading.case_type))}
    for f in reading.fills:
        value = f.value.strip()
        if f.field not in keys or not value or case.field_sources.get(f.field) == "lawyer":
            continue
        if f.quote and _norm(f.quote) not in heard and f.field not in ("facts_summary", "client_request"):
            continue
        case.fields[f.field] = value
        case.field_sources[f.field] = "ai"
        case.field_quotes[f.field] = f.quote
        if f.field == "client_name" and case.client_name in ("", "Nouveau client"):
            case.client_name = value
    known = {q.id: q for q in case.live_questions}
    out: list[LiveQuestion] = []
    for q in reading.questions:
        status = q.status if q.status in ("open", "asked", "answered") else "open"
        if q.id and q.id in known:
            known[q.id].status = status
            continue
        if sum(x.status != "answered" for x in [*case.live_questions, *out]) < MAX_AI_QUESTIONS:
            out.append(LiveQuestion(id=uuid.uuid4().hex[:8], question=q.question.strip(), status=status))
    case.live_questions += out
    case.asked_fields = [k for k in reading.asked_fields if k in keys and not case.fields.get(k)]
    for a in reading.alerts:
        if a.strip() and a.strip() not in case.alerts:
            case.alerts.append(a.strip())
    case.live_read_count += 1
    return case


# ---------------------------------------------------------------- ElevenLabs

def _key() -> str:
    if not settings.ELEVEN_LABS_API_KEY:
        raise exceptions.HTTPBaseException("Live listening is not configured (ELEVEN_LABS_API_KEY).")
    return settings.ELEVEN_LABS_API_KEY


async def scribe_token() -> str:
    """A single-use token (15 min) for Scribe Realtime from the browser."""
    async with httpx.AsyncClient(timeout=15) as http:
        r = await http.post(f"{ELEVENLABS}/v1/single-use-token/realtime_scribe", headers={"xi-api-key": _key()})
    if r.status_code >= 400:
        logger.error(f"[live] scribe token {r.status_code}: {r.text[:300]}")
        raise exceptions.HTTPBaseException("ElevenLabs refused the listening token.")
    return r.json()["token"]


async def demo_agent_url() -> str:
    """A signed URL for the demo's lawyer voice agent."""
    if not settings.ELEVENLABS_DEMO_AGENT_ID:
        raise exceptions.HTTPBaseException("The demo agent is not configured (ELEVENLABS_DEMO_AGENT_ID).")
    async with httpx.AsyncClient(timeout=15) as http:
        r = await http.get(f"{ELEVENLABS}/v1/convai/conversation/get-signed-url",
                           params={"agent_id": settings.ELEVENLABS_DEMO_AGENT_ID}, headers={"xi-api-key": _key()})
    if r.status_code >= 400:
        logger.error(f"[live] signed url {r.status_code}: {r.text[:300]}")
        raise exceptions.HTTPBaseException("ElevenLabs refused the demo agent.")
    return r.json()["signed_url"]

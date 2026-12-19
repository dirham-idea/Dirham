"""Dirham Lawyer (mobile PWA): a case from the first client meeting to an
opened chantier. Every route needs a logged-in user (mounted in main.py);
a case is visible to its org's members and changed by editors."""
from datetime import datetime, timezone
from typing import Optional

from beanie import PydanticObjectId
from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel, Field

from app import exceptions
from app.deps.deps import get_current_user
from app.models.job import JobType, ProcessingJob
from app.config import settings
from app.minio import DocumentBucket
import asyncio

from app.models.legal_case import AnalysisStatus, CaseStatus, Highlight, IntakeAnalysis, LegalCase, Recording, TranscriptLine
from app.models.organization import Role, role_at_least
from app.models.user import User
from app.services import legal_case_catalog as cat
from app.services import legal_cases as svc
from app.services import live_interview as live
from app.services import transcription
from app.services.activity import log_activity
from app.services.jetstream import publish_job
from app.services.organizations import get_or_create_personal_org, get_user_role_in_org

router = APIRouter(prefix="/legal-cases", tags=["Legal cases"])

MAX_INTAKE_CHARS = 30_000
MEETINGS = DocumentBucket(file_prefix="meetings")


class CaseIn(BaseModel):
    client_name: str = Field(min_length=1, max_length=200)
    intake_text: str = Field(default="", max_length=MAX_INTAKE_CHARS)
    case_type: Optional[str] = None
    org_id: Optional[str] = None


class CasePatch(BaseModel):
    client_name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    intake_text: Optional[str] = Field(default=None, max_length=MAX_INTAKE_CHARS)
    case_type: Optional[str] = None
    fields: Optional[dict[str, str]] = None
    highlights: Optional[list[Highlight]] = None
    # "ai": the app applied fills it heard (the demo's offline fills), not the
    # lawyer's typing, so the live reader may still update them.
    fill_source: Optional[str] = Field(default=None, pattern="^ai$")


def _check_type(slug: Optional[str]) -> None:
    if slug is not None and not cat.get_case_type(slug):
        raise exceptions.ValidationError(f"Unknown case type {slug!r}.")


def _view(case: LegalCase) -> dict:
    return {
        "id": str(case.id),
        "client_name": case.client_name,
        "case_type": case.case_type,
        "intake_text": case.intake_text,
        "highlights": [h.model_dump() for h in case.highlights],
        "fields": case.fields,
        "analysis": case.analysis.model_dump(mode="json"),
        "status": case.status.value,
        "project_id": case.project_id,
        "document_ids": case.document_ids,
        "missing_required": svc.missing_required(case),
        "transcript": [l.model_dump(mode="json") for l in case.transcript],
        "field_sources": case.field_sources,
        "field_quotes": case.field_quotes,
        "live_questions": [q.model_dump() for q in case.live_questions],
        "asked_fields": case.asked_fields,
        "alerts": case.alerts,
        "to_ask": svc.to_ask(case),
        "opened_at": case.opened_at,
        "created_at": case.created_at,
        "updated_at": case.updated_at,
    }


async def _case(case_id: str, user: User, write: bool = False) -> LegalCase:
    """404 when it doesn't exist or the caller isn't in its org, so a case's
    existence isn't leaked; 403 for a viewer trying to change it."""
    try:
        case = await LegalCase.get(PydanticObjectId(case_id))
    except Exception:
        case = None
    role = await get_user_role_in_org(str(user.id), case.org_id) if case else None
    if not case or not role:
        raise exceptions.NotFound("Case not found")
    if write and not role_at_least(role, Role.EDITOR):
        raise exceptions.Forbidden("You cannot change cases in this organization.")
    return case


@router.get("/catalog")
async def catalog():
    """Case types: their facts, required prior step, documents and deadlines."""
    return {"case_types": cat.catalog_payload(), "highlight_kinds": list(svc.HIGHLIGHT_KINDS)}


@router.get("/live/scribe-token")
async def live_scribe_token(user: User = Depends(get_current_user)):
    """A single-use token for ElevenLabs Scribe Realtime, for the browser."""
    return {"token": await live.scribe_token()}


@router.get("/live/demo-agent")
async def live_demo_agent(user: User = Depends(get_current_user)):
    """A signed URL for the demo's lawyer voice agent (ElevenLabs Agents)."""
    return {"signed_url": await live.demo_agent_url()}


@router.get("")
async def list_cases(user: User = Depends(get_current_user)):
    from app.services.projects import user_org_ids
    cases = await LegalCase.find({"org_id": {"$in": await user_org_ids(str(user.id))}}) \
        .sort("-updated_at").limit(200).to_list()
    return [_view(c) for c in cases]


@router.post("", status_code=201)
async def create_case(body: CaseIn, user: User = Depends(get_current_user)):
    _check_type(body.case_type)
    if body.org_id:
        role = await get_user_role_in_org(str(user.id), body.org_id)
        if not role or not role_at_least(role, Role.EDITOR):
            raise exceptions.Forbidden("You cannot create cases in this organization.")
        org_id = body.org_id
    else:
        org_id = str((await get_or_create_personal_org(str(user.id), user.full_name)).id)
    case = LegalCase(org_id=org_id, created_by=str(user.id), client_name=body.client_name.strip(),
                     intake_text=body.intake_text, case_type=body.case_type)
    await case.insert()
    await log_activity(org_id=org_id, actor_id=str(user.id), action_type="legal_case.created",
                       target_type="legal_case", target_id=str(case.id),
                       metadata={"client_name": case.client_name})
    return _view(case)


@router.get("/{case_id}")
async def get_case(case_id: str, user: User = Depends(get_current_user)):
    return _view(await _case(case_id, user))


@router.patch("/{case_id}")
async def update_case(case_id: str, body: CasePatch, user: User = Depends(get_current_user)):
    case = await _case(case_id, user, write=True)
    if case.status == CaseStatus.OPENED:
        raise exceptions.CaseConflict("This case is opened: edit its documents in the chantier.")
    _check_type(body.case_type)
    if body.client_name is not None:
        case.client_name = body.client_name.strip()
    if body.case_type is not None:
        case.case_type = body.case_type
    if body.fields is not None:
        fields = {k: v for k, v in body.fields.items() if isinstance(v, str)}
        # A value the lawyer changed is theirs: the live reader leaves it alone.
        for k in set(fields) | set(case.fields):
            if fields.get(k, "") != case.fields.get(k, ""):
                case.field_sources[k] = body.fill_source or "lawyer"
        case.fields = fields
    if body.intake_text is not None and body.intake_text != case.intake_text:
        # Highlights are offsets into the old text: they no longer point at
        # the right words, so they go and the analysis is stale.
        case.intake_text = body.intake_text
        case.highlights = []
        case.analysis = IntakeAnalysis()
    elif body.highlights is not None:
        n = len(case.intake_text)
        if any(not (0 <= h.start < h.end <= n) for h in body.highlights):
            raise exceptions.ValidationError("A highlight is outside the notes.")
        case.highlights = sorted(body.highlights, key=lambda h: h.start)
    case.updated_at = datetime.now(timezone.utc)
    await case.save()
    return _view(case)


@router.delete("/{case_id}")
async def delete_case(case_id: str, user: User = Depends(get_current_user)):
    case = await _case(case_id, user, write=True)
    if case.status == CaseStatus.OPENED:
        raise exceptions.CaseConflict("An opened case has a chantier and documents; it is not deleted from here.")
    await case.delete()
    return {"deleted": True}


async def _queue_analysis(case: LegalCase, user: User, recording: Optional[str] = None) -> dict:
    job = ProcessingJob(job_type=JobType.ANALYZE_INTAKE, created_by=user.email,
                        params={"case_id": str(case.id), "recording": recording})
    await job.insert()
    case.analysis = IntakeAnalysis(status=AnalysisStatus.RUNNING, job_id=str(job.id),
                                   stage="transcribing" if recording else "reading",
                                   updated_at=datetime.now(timezone.utc))
    await case.save()
    try:
        await publish_job(JobType.ANALYZE_INTAKE.value, str(job.id))
    except Exception as e:
        case.analysis.status = AnalysisStatus.FAILED
        case.analysis.error = "The job queue is unreachable."
        await case.save()
        raise exceptions.HTTPBaseException("The job queue is unreachable.") from e
    return {"job_id": str(job.id)}


@router.post("/{case_id}/analyze", status_code=202)
async def analyze_case(case_id: str, user: User = Depends(get_current_user)):
    """Queues the reading of the notes; poll the case's `analysis`."""
    case = await _case(case_id, user, write=True)
    if not case.intake_text.strip():
        raise exceptions.ValidationError("The notes are empty.")
    if case.analysis.status == AnalysisStatus.RUNNING:
        return {"job_id": case.analysis.job_id}
    return await _queue_analysis(case, user)


@router.post("/{case_id}/recording", status_code=202)
async def upload_recording(
    case_id: str,
    file: UploadFile = File(...),
    language: Optional[str] = Form(None),
    user: User = Depends(get_current_user),
):
    """The meeting's audio: stored, then transcribed on the server (Whisper)
    and read like typed notes, in one job; poll the case's `analysis`."""
    case = await _case(case_id, user, write=True)
    if case.status == CaseStatus.OPENED:
        raise exceptions.CaseConflict("This case is already opened.")
    if case.analysis.status == AnalysisStatus.RUNNING:
        raise exceptions.CaseConflict("A recording or the notes are already being read.")
    content_type = (file.content_type or "").split(";")[0]
    if not content_type.startswith("audio/") and content_type != "video/webm":
        raise exceptions.ValidationError("The file is not an audio recording.")
    data = await file.read()
    if not data:
        raise exceptions.ValidationError("The recording is empty.")
    if len(data) > settings.ASR_MAX_MB * 1024 * 1024:
        raise exceptions.ValidationError(f"The recording is over {settings.ASR_MAX_MB} MB.")
    name = await MEETINGS.put_bytes(data, content_type, filename=file.filename or "meeting")
    case.recordings.append(Recording(
        object_name=name, filename=file.filename or "meeting", content_type=content_type, size=len(data),
        language=language if language in transcription.LANGUAGES else None,
    ))
    return await _queue_analysis(case, user, recording=name)


@router.get("/{case_id}/preview")
async def preview_case(case_id: str, user: User = Depends(get_current_user)):
    """The documents and deadlines opening the case would produce."""
    return svc.preview(await _case(case_id, user), user.full_name)


@router.post("/{case_id}/open", status_code=201)
async def open_case(case_id: str, user: User = Depends(get_current_user)):
    case = await _case(case_id, user, write=True)
    if case.status == CaseStatus.OPENED:
        raise exceptions.CaseConflict("This case is already opened.", extra_details={"project_id": case.project_id})
    missing = svc.missing_required(case)
    if missing:
        raise exceptions.ValidationError("Some required facts are missing.", extra_details={"missing": missing})
    project, docs = await svc.open_case(case, str(user.id), user.full_name)
    await log_activity(org_id=case.org_id, actor_id=str(user.id), action_type="legal_case.opened",
                       target_type="legal_case", target_id=str(case.id),
                       metadata={"project_id": str(project.id), "documents": len(docs)})
    return {"case": _view(case), "project_id": str(project.id), "document_ids": [str(d.id) for d in docs]}


class LineIn(BaseModel):
    speaker: Optional[str] = Field(default=None, pattern="^(lawyer|client)$")
    text: str = Field(min_length=1, max_length=4000)


class LinesIn(BaseModel):
    lines: list[LineIn] = Field(min_length=1, max_length=50)


@router.post("/{case_id}/transcript")
async def append_transcript(case_id: str, body: LinesIn, user: User = Depends(get_current_user)):
    """Live interview: appends finished sentences to the case's transcript."""
    case = await _case(case_id, user, write=True)
    if case.status == CaseStatus.OPENED:
        raise exceptions.CaseConflict("This case is already opened.")
    case.transcript += [TranscriptLine(speaker=l.speaker, text=l.text.strip()) for l in body.lines if l.text.strip()]
    case.updated_at = datetime.now(timezone.utc)
    await case.save()
    return _view(case)


@router.post("/{case_id}/live-read")
async def live_read(case_id: str, user: User = Depends(get_current_user)):
    """Live interview: reads the transcript so far and fills the form.

    Inline rather than a job on purpose: it runs every few seconds while the
    client talks, and a queue round trip would make the form lag the
    conversation. The reading is applied to a fresh copy of the case, so a
    field the lawyer typed meanwhile still wins."""
    case = await _case(case_id, user, write=True)
    if case.status == CaseStatus.OPENED:
        raise exceptions.CaseConflict("This case is already opened.")
    if not case.transcript:
        return _view(case)
    reading = await asyncio.to_thread(live.read_live, case)
    case = await _case(case_id, user, write=True)
    live.apply_live(case, reading)
    case.updated_at = datetime.now(timezone.utc)
    await case.save()
    return _view(case)

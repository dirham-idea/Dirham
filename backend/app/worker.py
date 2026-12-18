"""
JetStream consumer process for the contract-processing pipeline.

Runs as its own container, separate from the FastAPI web process, precisely
so that a `uv run uvicorn --reload` restart of the API (or a crash) never
kills a job partway through — the job is durably queued in JetStream and
this process is the only thing that needs to be alive to keep working
through it.

Run with: uv run python -m app.worker
"""
import asyncio
import json
import signal
from datetime import datetime, timezone

import nats
from beanie import PydanticObjectId, init_beanie
from beanie.operators import In
from nats.js.api import ConsumerConfig
from pymongo import AsyncMongoClient
from qdrant_client import AsyncQdrantClient

from app.config import settings
from app.minio import init_minio_client
from app.models.contract_analysis import ContractAnalysis
from app.models.review_round import ReviewRound
from app.models.owner_feedback import FindingDecision, OwnerRequirement
from app.models.contract_version import ContractVersion
from app.models.activity import ActivityLog
from app.models.documentUploaded import ContractDocument
from app.models.integrations import Integration, IntegrationSyncLog
from app.models.job import JobStatus, ProcessingJob
from app.models.legal_case import LegalCase
from app.models.notification import Notification, NotificationPreferences
from app.models.organization import Invite, Membership, Organization
from app.models.policy import Template
from app.models.user import User
from app.services.embedding import TextDocumentProcessor
from app.services.law_graph import LawGraph
from app.services.llm import compliance_job_concurrency
from app.services.jetstream import STREAM_NAME, SUBJECT_PREFIX, ensure_stream
from app.services.jobs import (
    run_compliance_check_job,
    run_discover_policies_job,
    run_analyze_intake_job,
    run_requirement_check_job,
    run_law_domain_job,
    run_law_summary_job,
    run_extract_clauses_job,
)

CONSUMER_NAME = "contract-pipeline-worker"
EXTRACTION_CONSUMER_NAME = "contract-extraction-worker"

# Two lanes, each with its own durable consumer. Heavy jobs (compliance,
# policy discovery) run compliance_job_concurrency() at a time: one on a local
# Ollama, where two at once was observed overheating the machine and pushing
# agents past their timeout; a few on Brev or a hosted API, which batch
# concurrent requests, so one user's check no longer waits behind another's.
# Clause extraction is light now (#45: numbering is split by code, then one
# small classifier call; OCR is remote), so it gets its own lane and a new
# upload no longer waits minutes behind someone's compliance check.
# The requirement check's Retry (FR-REV-06) is an LLM call too: heavy lane.
HEAVY_SUBJECTS = [
    f"{SUBJECT_PREFIX}.compliance_check",
    f"{SUBJECT_PREFIX}.discover_policies",
    f"{SUBJECT_PREFIX}.requirement_check",
    f"{SUBJECT_PREFIX}.law_domain",
    f"{SUBJECT_PREFIX}.law_summary",
]
# Reading a short intake note is one call: light lane, so a lawyer in a
# meeting never waits behind a compliance check.
EXTRACTION_SUBJECTS = [f"{SUBJECT_PREFIX}.extract_clauses", f"{SUBJECT_PREFIX}.analyze_intake"]
EXTRACTION_SUBJECT = EXTRACTION_SUBJECTS[0]

# JetStream's default ack-wait (30s) is far shorter than these jobs take —
# it was redelivering (and re-running from scratch) still-in-progress
# extraction/compliance jobs, doubling LLM load for no reason. Rather than
# guess a single fixed timeout large enough for every possible job, the ack
# deadline is refreshed periodically via msg.in_progress() (see
# _heartbeat_in_progress) while the job actually runs, so ack_wait only
# needs to cover the gap between heartbeats, not the whole job.
ACK_WAIT_SECONDS = 60
HEARTBEAT_INTERVAL_SECONDS = 20
# Refresh the job's updated_at every third beat (once a minute).
JOB_TOUCH_EVERY_BEATS = 3
MAX_DELIVER = 3

JOB_HANDLERS = {
    "extract_clauses": run_extract_clauses_job,
    "compliance_check": run_compliance_check_job,
    "discover_policies": run_discover_policies_job,
    "requirement_check": run_requirement_check_job,
    "analyze_intake": run_analyze_intake_job,
    "law_domain": run_law_domain_job,
    "law_summary": run_law_summary_job,
}


# Every Beanie document a job handler reads or writes, directly or through a
# service (services/jobs.py -> log_activity, notifications, webhooks). The
# worker is a separate process, so a model missing here is uninitialized in
# it: ActivityLog was, and every org contract's extraction/compliance job
# crashed on its final log_activity with "AttributeError: org_id" and was
# redelivered forever. Covered by tests/unit/test_worker_models.py.
WORKER_DOCUMENT_MODELS = [
    ActivityLog,
    Notification,
    NotificationPreferences,
    Template,
    ContractDocument,
    User,
    ProcessingJob,
    Organization,
    Membership,
    Invite,
    Integration,
    IntegrationSyncLog,
    # Extraction snapshots a version's clauses and compliance stores each
    # analysis (FR-REV-02).
    ContractVersion,
    ContractAnalysis,
    ReviewRound,
    # The round carries owner decisions and reads requirements (FR-REV-05/06).
    FindingDecision,
    OwnerRequirement,
    # Dirham Lawyer: the intake job reads and writes the case.
    LegalCase,
]


async def init_db() -> None:
    mongo_client: AsyncMongoClient = AsyncMongoClient(settings.MONGO_URI)
    mongo_db = mongo_client[settings.MONGO_DB]
    await init_beanie(database=mongo_db, document_models=WORKER_DOCUMENT_MODELS)


async def _touch_job(job_id: str) -> None:
    """Moves a running job's updated_at forward. The page treats a job with
    no update for STALE_JOB_THRESHOLD_SECONDS as orphaned and fails it, and a
    single agent stage (the compliance agents on a long contract) can run
    longer than that without reporting progress: without this the check was
    marked failed while the worker was still running it."""
    await ProcessingJob.find(
        ProcessingJob.id == PydanticObjectId(job_id),
        In(ProcessingJob.status, [JobStatus.PENDING, JobStatus.RUNNING]),
    ).update({"$set": {"updated_at": datetime.now(timezone.utc)}})


async def _heartbeat_in_progress(msg, job_id: str | None = None) -> None:
    """Keeps telling JetStream "still working on it" for as long as the job
    runs, so a long LLM call never crosses the (deliberately short)
    ack_wait and gets redelivered/duplicated mid-flight. Every few beats it
    also refreshes the job's own updated_at (see _touch_job)."""
    beats = 0
    while True:
        await asyncio.sleep(HEARTBEAT_INTERVAL_SECONDS)
        try:
            await msg.in_progress()
        except Exception:
            return
        beats += 1
        if job_id and beats % JOB_TOUCH_EVERY_BEATS == 0:
            try:
                await _touch_job(job_id)
            except Exception as e:
                print(f"Couldn't refresh job {job_id}: {e}")


async def handle_message(msg) -> None:
    try:
        job_id = json.loads(msg.data.decode()).get("job_id")
    except Exception:
        job_id = None
    heartbeat = asyncio.create_task(_heartbeat_in_progress(msg, job_id))
    try:
        data = json.loads(msg.data.decode())
        job_type = msg.subject.split(".", 1)[1]
        handler = JOB_HANDLERS.get(job_type)
        if not handler:
            print(f"Unknown job type on subject {msg.subject}, dropping")
            await msg.ack()
            return

        # The worker pre-fetches a batch and keeps every message "in
        # progress" while they wait their turn, so a restart hands the
        # whole batch back — including jobs that already finished. Re-running
        # one repeats a paid LLM call and can overwrite newer results.
        existing = await ProcessingJob.get(data["job_id"])
        if existing and existing.status in (JobStatus.COMPLETED, JobStatus.FAILED):
            print(f"Skipping redelivered {job_type} job {data['job_id']}: already {existing.status.value}")
            await msg.ack()
            return

        contract_id = data.get("contract_id")
        print(f"Processing {job_type} job {data['job_id']}" + (f" for contract {contract_id}" if contract_id else ""))
        await handler(data["job_id"], contract_id)
        await msg.ack()
    except Exception as e:
        # The job's own try/except already records failure onto the
        # ProcessingJob doc for anything inside the handler. This outer
        # catch is for failures in the plumbing itself (bad JSON, DB
        # unreachable, etc.) — ack anyway rather than let JetStream
        # redeliver an expensive LLM job indefinitely on a poison message.
        print(f"Worker error handling message: {e}")
        await msg.ack()
    finally:
        heartbeat.cancel()


async def _run_lane(js, durable: str, subjects: list, concurrency: int, stop: asyncio.Event) -> None:
    """Pulls the jobs of `subjects` and runs at most `concurrency` of them
    at a time."""
    # A durable consumer's config (ack_wait, max_deliver, filter, ...) is
    # fixed at creation time and NOT updated by a later pull_subscribe call
    # with a different config= — so if one already exists (e.g. from before
    # this tuning was added, or the old single `jobs.>` consumer), drop it
    # first so the values below actually take effect.
    try:
        await js.delete_consumer(STREAM_NAME, durable)
    except Exception:
        pass

    sub = await js.pull_subscribe(
        subjects[0],
        durable=durable,
        stream=STREAM_NAME,
        config=ConsumerConfig(ack_wait=ACK_WAIT_SECONDS, max_deliver=MAX_DELIVER, filter_subjects=subjects),
    )
    slots = asyncio.Semaphore(concurrency)
    while not stop.is_set():
        # Fetch only when a job can start now: a fetched message sits "in
        # progress" while it waits, and a restart hands it back.
        await slots.acquire()
        try:
            msgs = await sub.fetch(batch=1, timeout=5)
        except nats.errors.TimeoutError:
            slots.release()
            continue
        if not msgs:
            slots.release()
        for msg in msgs[:1]:
            asyncio.create_task(_release_after(handle_message(msg), slots))


async def _release_after(job, semaphore: asyncio.Semaphore) -> None:
    try:
        await job
    finally:
        semaphore.release()


async def main() -> None:
    await init_db()
    # main.py's lifespan does this for the web process, but this worker is a
    # separate process (see module docstring) — without it, policy-scoped
    # compliance checks (which always run here, never in the web process)
    # silently retrieve zero policy clauses from Qdrant (PRD D-1).
    await TextDocumentProcessor.init(AsyncQdrantClient(url=settings.QDRANT_URL, port=6333))
    # Same reason for the law graph (#23); non-fatal if Neo4j is down.
    await LawGraph.init()
    # Same reason: the extraction job now fetches the originally uploaded
    # file back out of MinIO to OCR/parse it (#53), which needs the bucket
    # client this worker process never had before.
    await init_minio_client(
        minio_host=settings.MINIO_HOST,
        minio_port=settings.MINIO_PORT,
        minio_root_user=settings.MINIO_ROOT_USER,
        minio_root_password=settings.MINIO_ROOT_PASSWORD,
    )

    nc = await nats.connect(settings.NATS_URL)
    js = nc.jetstream()
    await ensure_stream(js)

    stop = asyncio.Event()
    loop = asyncio.get_event_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)

    print("Worker started, waiting for jobs...")
    await asyncio.gather(
        _run_lane(js, CONSUMER_NAME, HEAVY_SUBJECTS, compliance_job_concurrency(), stop),
        _run_lane(js, EXTRACTION_CONSUMER_NAME, EXTRACTION_SUBJECTS, settings.EXTRACTION_CONCURRENCY, stop),
    )

    await nc.close()
    await LawGraph.close()


if __name__ == "__main__":
    asyncio.run(main())

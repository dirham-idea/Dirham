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

import nats
from beanie import init_beanie
from nats.js.api import ConsumerConfig
from pymongo import AsyncMongoClient
from qdrant_client import AsyncQdrantClient

from app.config import settings
from app.minio import init_minio_client
from app.models.activity import ActivityLog
from app.models.documentUploaded import ContractDocument
from app.models.integrations import Integration, IntegrationSyncLog
from app.models.job import JobStatus, ProcessingJob
from app.models.notification import Notification, NotificationPreferences
from app.models.organization import Invite, Membership, Organization
from app.models.policy import Template
from app.models.user import User
from app.services.embedding import TextDocumentProcessor
from app.services.law_graph import LawGraph
from app.services.jetstream import STREAM_NAME, SUBJECT_PREFIX, ensure_stream
from app.services.jobs import (
    run_compliance_check_job,
    run_discover_policies_job,
    run_extract_clauses_job,
)

CONSUMER_NAME = "contract-pipeline-worker"

# Strictly one job at a time — these are heavy local-LLM calls all backed by
# the same single Ollama instance on the host machine. Running more than one
# concurrently was directly observed causing CPU/heat spikes and pushing
# agents past their timeout (two jobs = two models competing for the same
# GPU/CPU at once). One at a time trades throughput for a machine that
# doesn't overheat and results that don't silently degrade under contention.
MAX_CONCURRENT_JOBS = 1

# JetStream's default ack-wait (30s) is far shorter than these jobs take —
# it was redelivering (and re-running from scratch) still-in-progress
# extraction/compliance jobs, doubling LLM load for no reason. Rather than
# guess a single fixed timeout large enough for every possible job, the ack
# deadline is refreshed periodically via msg.in_progress() (see
# _heartbeat_in_progress) while the job actually runs, so ack_wait only
# needs to cover the gap between heartbeats, not the whole job.
ACK_WAIT_SECONDS = 60
HEARTBEAT_INTERVAL_SECONDS = 20
MAX_DELIVER = 3

JOB_HANDLERS = {
    "extract_clauses": run_extract_clauses_job,
    "compliance_check": run_compliance_check_job,
    "discover_policies": run_discover_policies_job,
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
]


async def init_db() -> None:
    mongo_client: AsyncMongoClient = AsyncMongoClient(settings.MONGO_URI)
    mongo_db = mongo_client[settings.MONGO_DB]
    await init_beanie(database=mongo_db, document_models=WORKER_DOCUMENT_MODELS)


async def _heartbeat_in_progress(msg) -> None:
    """Keeps telling JetStream "still working on it" for as long as the job
    runs, so a long LLM call never crosses the (deliberately short)
    ack_wait and gets redelivered/duplicated mid-flight."""
    while True:
        await asyncio.sleep(HEARTBEAT_INTERVAL_SECONDS)
        try:
            await msg.in_progress()
        except Exception:
            return


async def handle_message(msg, semaphore: asyncio.Semaphore) -> None:
    async with semaphore:
        heartbeat = asyncio.create_task(_heartbeat_in_progress(msg))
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

    # A durable consumer's config (ack_wait, max_deliver, ...) is fixed at
    # creation time and NOT updated by a later pull_subscribe call with a
    # different config= — so if one already exists (e.g. from before this
    # tuning was added), drop it first to make sure the values below
    # actually take effect rather than silently keeping stale settings.
    try:
        await js.delete_consumer(STREAM_NAME, CONSUMER_NAME)
    except Exception:
        pass

    sub = await js.pull_subscribe(
        f"{SUBJECT_PREFIX}.>",
        durable=CONSUMER_NAME,
        stream=STREAM_NAME,
        config=ConsumerConfig(ack_wait=ACK_WAIT_SECONDS, max_deliver=MAX_DELIVER),
    )
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_JOBS)

    stop = asyncio.Event()
    loop = asyncio.get_event_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)

    print("Worker started, waiting for jobs...")
    while not stop.is_set():
        try:
            msgs = await sub.fetch(batch=MAX_CONCURRENT_JOBS, timeout=5)
        except nats.errors.TimeoutError:
            continue

        for msg in msgs:
            asyncio.create_task(handle_message(msg, semaphore))

    await nc.close()
    await LawGraph.close()


if __name__ == "__main__":
    asyncio.run(main())

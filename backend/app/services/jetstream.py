"""
Durable job queue backed by NATS JetStream.

Why JetStream instead of a plain in-process asyncio task: the previous design
ran extraction/compliance-check as a blocking call inside the HTTP request
handler. Any backend restart (including uvicorn's --reload during dev)
silently killed whatever was in flight. JetStream persists the message to
disk on publish, independent of whether any web process is even running —
the message is durably queued and only removed once a worker explicitly acks
it, so a job survives the web container restarting, crashing, or reloading.
"""
import json
from typing import Optional

import nats
from nats.js.api import StreamConfig
from nats.js.errors import BadRequestError

from app.config import settings

STREAM_NAME = "JOBS"
SUBJECT_PREFIX = "jobs"

_nc: nats.aio.client.Client | None = None
_js = None


async def get_jetstream():
    global _nc, _js
    if _js is None:
        nc = await nats.connect(settings.NATS_URL)
        js = nc.jetstream()
        await ensure_stream(js)
        _nc, _js = nc, js
    return _js


async def get_nats_connection() -> "nats.aio.client.Client":
    """The raw NATS connection, for core pub/sub (fire-and-forget fan-out) —
    distinct from `get_jetstream()`'s durable, `jobs.>`-scoped stream.
    services/collab_broadcast.py uses this to relay collaborative-editing
    updates between backend replicas (#86); nothing durable is needed there,
    only "every other connected replica right now." Reuses the same
    connection get_jetstream() already opens, so this never doubles up on
    connections regardless of which one a caller reaches for first."""
    await get_jetstream()
    assert _nc is not None
    return _nc


async def ensure_stream(js) -> None:
    try:
        await js.add_stream(
            StreamConfig(
                name=STREAM_NAME,
                subjects=[f"{SUBJECT_PREFIX}.>"],
                # File storage (the default) is what makes this durable —
                # messages survive a NATS container restart too, not just a
                # backend restart.
            )
        )
    except BadRequestError:
        # Stream already exists — fine, this call is meant to be idempotent
        # so both the API process and the worker process can call it safely
        # on startup without coordinating who creates it first.
        pass


async def publish_job(job_type: str, job_id: str, contract_id: Optional[str] = None) -> None:
    js = await get_jetstream()
    payload = json.dumps({"job_id": job_id, "contract_id": contract_id}).encode()
    await js.publish(f"{SUBJECT_PREFIX}.{job_type}", payload)


async def close_jetstream() -> None:
    global _nc, _js
    if _nc is not None:
        await _nc.close()
        _nc = None
        _js = None

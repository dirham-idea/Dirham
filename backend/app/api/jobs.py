import asyncio
import json

from beanie import PydanticObjectId
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.deps.roles import require_job_contract_role
from app.models.job import ProcessingJob
from app.models.organization import Role
from app.services.jobs import job_payload

router = APIRouter(prefix="/jobs", tags=["Jobs"])

# How often the SSE stream re-checks the job doc in Mongo. The job itself is
# a single process (this worker's process is separate from the API process),
# so polling the doc is the simplest way for the API to observe progress
# without any direct channel to the worker.
POLL_INTERVAL_SECONDS = 0.75


@router.get("/{job_id}")
async def get_job(job: ProcessingJob = Depends(require_job_contract_role(Role.VIEWER))):
    return job_payload(job)


@router.get("/{job_id}/stream")
async def stream_job(job_id: PydanticObjectId, _job: ProcessingJob = Depends(require_job_contract_role(Role.VIEWER))):
    async def event_stream():
        while True:
            job = await ProcessingJob.get(job_id)
            if not job:
                yield f"event: error\ndata: {json.dumps({'error': 'Job not found'})}\n\n"
                return

            yield f"data: {json.dumps(job_payload(job))}\n\n"

            if job.status in ("completed", "failed"):
                return

            await asyncio.sleep(POLL_INTERVAL_SECONDS)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            # Disables response buffering on any proxy that respects this
            # (nginx in particular) — irrelevant here since there's no proxy
            # in front of the dev stack, but harmless to set defensively.
            "X-Accel-Buffering": "no",
        },
    )

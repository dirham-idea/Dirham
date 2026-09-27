"""A restart redelivers every in-flight message; a job that already finished
must be acked and skipped, not re-run (a repeated paid LLM call)."""
import json

from app import worker
from app.models.job import JobStatus, JobType, ProcessingJob


class _FakeMsg:
    def __init__(self, job_id, contract_id="c1", subject="jobs.extract_clauses"):
        self.data = json.dumps({"job_id": job_id, "contract_id": contract_id}).encode()
        self.subject = subject
        self.acked = False

    async def ack(self):
        self.acked = True

    async def in_progress(self):
        pass


async def _run(monkeypatch, status):
    import asyncio

    calls = []

    async def _handler(job_id, contract_id):
        calls.append(job_id)

    monkeypatch.setitem(worker.JOB_HANDLERS, "extract_clauses", _handler)
    job = ProcessingJob(contract_id="c1", job_type=JobType.EXTRACT_CLAUSES, status=status)
    await job.insert()
    msg = _FakeMsg(str(job.id))
    await worker.handle_message(msg, asyncio.Semaphore(1))
    return msg, calls


async def test_finished_job_redelivery_is_acked_and_skipped(db, monkeypatch):
    for status in (JobStatus.COMPLETED, JobStatus.FAILED):
        msg, calls = await _run(monkeypatch, status)
        assert msg.acked and calls == []


async def test_pending_job_still_runs(db, monkeypatch):
    msg, calls = await _run(monkeypatch, JobStatus.PENDING)
    assert msg.acked and len(calls) == 1

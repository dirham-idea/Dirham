"""Uploads must not wait behind compliance: extraction jobs have their own
durable consumer and concurrency, beside the one-at-a-time heavy lane."""
import asyncio

import nats
import pytest

from app import worker


class _Msg:
    def __init__(self, subject):
        self.subject = subject


class _Sub:
    def __init__(self, subject, count):
        self.queue = [_Msg(subject) for _ in range(count)]

    async def fetch(self, batch, timeout):
        assert batch == 1
        if not self.queue:
            await asyncio.sleep(0.01)
            raise nats.errors.TimeoutError
        return [self.queue.pop(0)]


class _JetStream:
    def __init__(self, jobs_per_subject):
        self.jobs, self.consumers, self.deleted = jobs_per_subject, {}, []

    async def delete_consumer(self, stream, durable):
        self.deleted.append(durable)

    async def pull_subscribe(self, subject, durable, stream, config):
        self.consumers[durable] = config.filter_subjects
        return _Sub(subject, self.jobs.get(subject, 0))


async def test_extraction_runs_beside_a_busy_heavy_lane(monkeypatch):
    running = {"heavy": 0, "extract": 0}
    peak = {"heavy": 0, "extract": 0}
    done = []

    async def _handle(msg):
        lane = "extract" if msg.subject == worker.EXTRACTION_SUBJECT else "heavy"
        running[lane] += 1
        peak[lane] = max(peak[lane], running[lane])
        await asyncio.sleep(0.3 if lane == "heavy" else 0.05)
        running[lane] -= 1
        done.append(lane)

    monkeypatch.setattr(worker, "handle_message", _handle)
    js = _JetStream({"jobs.compliance_check": 2, worker.EXTRACTION_SUBJECT: 4})
    stop = asyncio.Event()
    lanes = asyncio.gather(
        worker._run_lane(js, worker.CONSUMER_NAME, worker.HEAVY_SUBJECTS, 1, stop),
        worker._run_lane(js, worker.EXTRACTION_CONSUMER_NAME, [worker.EXTRACTION_SUBJECT], 2, stop),
    )
    await asyncio.sleep(0.25)
    # all four extractions finished while the first compliance job still runs
    assert done.count("extract") == 4 and "heavy" not in done
    await asyncio.sleep(0.5)
    stop.set()
    await asyncio.wait_for(lanes, timeout=6)

    assert peak == {"heavy": 1, "extract": 2}
    assert js.consumers == {
        worker.CONSUMER_NAME: ["jobs.compliance_check", "jobs.discover_policies", "jobs.requirement_check", "jobs.law_domain", "jobs.law_summary"],
        worker.EXTRACTION_CONSUMER_NAME: [worker.EXTRACTION_SUBJECT],
    }
    # stale consumers (e.g. the old single `jobs.>` one) are dropped first
    assert set(js.deleted) == {worker.CONSUMER_NAME, worker.EXTRACTION_CONSUMER_NAME}


def test_every_job_type_has_a_lane():
    lanes = set(worker.HEAVY_SUBJECTS) | set(worker.EXTRACTION_SUBJECTS)
    assert {f"jobs.{t}" for t in worker.JOB_HANDLERS} == lanes

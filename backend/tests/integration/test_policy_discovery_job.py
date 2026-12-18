"""The discover endpoint, the job handler around the (stubbed) pipeline, and
who may read a contract-less job (FR-POL-05)."""
from app.exceptions import LLMTimeout
from app.models.job import JobStatus, JobType, ProcessingJob
from app.services import jobs
from app.services.policy_discovery import DiscoveredClause, DiscoveredPolicy, SearchHit, Source
from tests.conftest import register

PAGE = "§ 26 Personenbezogene Daten von Beschäftigten dürfen nur verarbeitet werden, wenn dies erforderlich ist."
SOURCE = Source(url="https://www.gesetze-im-internet.de/bdsg_2018/", title="BDSG", text="...", full_text=PAGE)
EXCERPT = "Personenbezogene Daten von Beschäftigten dürfen nur verarbeitet werden"


async def _job(created_by: str = "a@example.com") -> ProcessingJob:
    job = ProcessingJob(
        job_type=JobType.DISCOVER_POLICIES, created_by=created_by,
        params={"country": "Germany", "policy_type": "Data Protection"},
    )
    return await job.insert()


def _stub_pipeline(monkeypatch, hits=None, sources=None, drafted=None, draft_error=None):
    monkeypatch.setattr(jobs, "search_sources", lambda f, c: [SearchHit(SOURCE.url, "BDSG")] if hits is None else hits)
    monkeypatch.setattr(jobs, "fetch_sources", lambda h, field="": [SOURCE] if sources is None else sources)

    def draft(field, country, srcs):
        if draft_error:
            raise draft_error
        return drafted or []
    monkeypatch.setattr(jobs, "draft_policies", draft)


async def test_discover_endpoint_queues_a_job_owned_by_the_caller(api, monkeypatch):
    published = []

    async def fake_publish(job_type, job_id, contract_id=None):
        published.append((job_type, job_id, contract_id))
    monkeypatch.setattr("app.api.policy.publish_job", fake_publish)

    user = await register(api)
    res = await api.post("/templates/discover", json={"country": "Germany", "policy_type": "Data Protection"})
    assert res.status_code == 202, res.text
    job = await ProcessingJob.get(res.json()["job_id"])
    assert job.created_by == user["email"] and job.contract_id is None
    assert job.params == {"country": "Germany", "policy_type": "Data Protection"}
    assert published == [("discover_policies", str(job.id), None)]


async def test_discover_endpoint_validates_input(api):
    await register(api)
    res = await api.post("/templates/discover", json={"country": "", "policy_type": "Data Protection"})
    assert res.status_code == 422


async def test_job_completes_with_only_grounded_candidates(db, monkeypatch):
    clause = [DiscoveredClause(title="Lawful basis", text="Only with a lawful basis.", source_excerpt=EXCERPT)]
    off_page = [DiscoveredClause(title="Fines", text="Fines.", source_excerpt="Ein Bußgeld bis zu fünfzigtausend Euro wird verhängt.")]
    _stub_pipeline(monkeypatch, drafted=[
        DiscoveredPolicy(name="BDSG", description="d", source_url=SOURCE.url, clauses=clause + off_page),
        DiscoveredPolicy(name="Invented Act", description="d", source_url="https://nowhere.example", clauses=clause),
        DiscoveredPolicy(name="Off-page Act", description="d", source_url=SOURCE.url, clauses=off_page),
    ])
    job = await _job()
    await jobs.run_discover_policies_job(str(job.id))
    job = await ProcessingJob.get(job.id)
    assert job.status == JobStatus.COMPLETED
    assert [c["name"] for c in job.result["candidates"]] == ["BDSG"]
    assert [c["title"] for c in job.result["candidates"][0]["clauses"]] == ["Lawful basis"]  # off-page excerpt never reaches it
    assert job.result["sources"] == [{"url": SOURCE.url, "title": "BDSG"}]


async def test_no_official_hit_gives_the_explicit_no_official_source_result(db, monkeypatch):
    _stub_pipeline(monkeypatch, hits=[])
    job = await _job()
    await jobs.run_discover_policies_job(str(job.id))
    job = await ProcessingJob.get(job.id)
    assert job.status == JobStatus.COMPLETED and job.stage_message == "No official source found"
    assert job.result["candidates"] == [] and job.result["no_official_source"] is True
    assert "official sources for Germany" in job.result["reason"]


async def test_a_country_without_configured_sources_is_said_without_searching(db, monkeypatch):
    def _never(field, country):
        raise AssertionError("searched")

    monkeypatch.setattr(jobs, "search_sources", _never)
    job = ProcessingJob(job_type=JobType.DISCOVER_POLICIES, created_by="a@example.com",
                        params={"country": "Qatar", "policy_type": "Labor"})
    await job.insert()
    await jobs.run_discover_policies_job(str(job.id))
    job = await ProcessingJob.get(job.id)
    assert job.status == JobStatus.COMPLETED and job.result["no_official_source"] is True
    assert job.result["reason"] == "No official sources are configured for Qatar yet."


async def test_agent_failure_fails_the_job_instead_of_returning_nothing(db, monkeypatch):
    _stub_pipeline(monkeypatch, draft_error=LLMTimeout())
    job = await _job()
    await jobs.run_discover_policies_job(str(job.id))
    job = await ProcessingJob.get(job.id)
    assert job.status == JobStatus.FAILED
    assert job.result is None
    assert "did not respond in time" in job.error


async def test_only_the_requester_can_read_a_discovery_job(api, make_client):
    owner = await register(api)
    job = await _job(created_by=owner["email"])
    assert (await api.get(f"/jobs/{job.id}")).status_code == 200

    other = make_client()
    await register(other)
    assert (await other.get(f"/jobs/{job.id}")).status_code == 404
    assert (await other.get(f"/jobs/{job.id}/stream")).status_code == 404

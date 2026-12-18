"""FR-REV-06 (#80): the compliance job checks the owner's requirements on
the new version and stores the results on the round. The requirement agent,
the compliance agents and law retrieval are stubbed at their boundary."""
import pytest

from app.api import owner_feedback as owner_api
from app.exceptions import LLMUnavailable
from app.models.documentUploaded import ContractDocument, StageStatus
from app.models.job import JobStatus, JobType, ProcessingJob
from app.models.organization import Membership, Organization, Role
from app.models.review_round import ReviewRound
from app.services import jobs as jobs_service
from app.services import requirement_check as rc
from app.services.compliance_check import ComplianceCheckResult, ComplianceMetrics
from app.services.law_retrieval import LawContext
from tests.conftest import register


def _result():
    return ComplianceCheckResult(
        findings=[], metrics=ComplianceMetrics(
            overall_score=0.5, completeness_score=1.0, total_findings=0, critical_count=0, high_count=0,
            medium_count=0, low_count=0, domains_analyzed=[], missing_critical_clauses=[],
        ),
        contract_id="x", agents_used=[], failed_checks=[], executive_summary="s", recommendation="REVIEW",
        required_actions=[],
    )


@pytest.fixture(autouse=True)
def _stubs(monkeypatch):
    async def _resolve(clauses, qdrant, driver_factory, jurisdiction=None, **kw):
        return LawContext(jurisdiction="DZ", skipped="no DZ law is imported yet")

    async def _record(*args, **kwargs):
        return True

    monkeypatch.setattr(jobs_service, "resolve_law_context", _resolve)
    monkeypatch.setattr(jobs_service, "record_findings", _record)
    monkeypatch.setattr(jobs_service.TextDocumentProcessor, "_require_client", staticmethod(lambda: object()))
    monkeypatch.setattr(jobs_service, "check_compliance", lambda **kwargs: _result())


async def _contract(owner_id):
    org = Organization(name="Acme", created_by=owner_id)
    await org.insert()
    await Membership(user_id=owner_id, org_id=str(org.id), role=Role.ADMIN).insert()
    contract = ContractDocument(
        file_name="cdd.txt", file_id="f1", content="...", org_id=str(org.id), created_by=owner_id,
        clauses=[{"clause_id": "1", "heading": "Trial", "text": "The trial period is twelve months.", "level": 1}],
    )
    contract.extraction.status = StageStatus.DONE
    await contract.insert()
    return contract


async def _check(contract_id):
    job = ProcessingJob(contract_id=str(contract_id), job_type=JobType.COMPLIANCE_CHECK)
    await job.insert()
    await jobs_service.run_compliance_check_job(str(job.id), str(contract_id))


async def _second_version(api, contract):
    """v1 checked, a requirement written, clause 1 rewritten, v2 checked."""
    await _check(contract.id)
    req = (await api.post(f"/contract/{contract.id}/requirements",
                          json={"target_clause_id": "1", "expected": "Six months at most."})).json()
    contract = await ContractDocument.get(contract.id)
    res = await api.patch(f"/contract/{contract.id}/clauses/1",
                          json={"text": "The trial period is six months.", "expected_version": contract.version})
    assert res.status_code == 200
    await _check(contract.id)
    return req, await ReviewRound.find_one(ReviewRound.contract_id == str(contract.id))


async def test_requirement_met_with_a_verified_quote_is_stored_on_the_round(api, monkeypatch):
    seen = []

    def _ask(batch, clauses):
        seen.append(batch)
        return [{"requirement_id": batch[0]["requirement_id"], "status": "met", "clause_id": "1",
                 "quote": "The trial period is six months", "explanation": "Six months."}]

    monkeypatch.setattr(rc, "_ask", _ask)
    owner = await register(api)
    req, round_ = await _second_version(api, await _contract(owner["id"]))

    assert round_.requirement_check == {"status": "done"}
    [result] = round_.requirement_results
    assert result["requirement_id"] == req["id"] and result["status"] == "met"
    assert result["expected"] == "Six months at most."
    assert seen and seen[0][0]["expected"] == "Six months at most."


async def test_agent_failure_marks_requirements_not_checked_and_retry_reruns_them(api, monkeypatch):
    def _down(batch, clauses):
        raise LLMUnavailable()

    monkeypatch.setattr(rc, "_ask", _down)
    owner = await register(api)
    contract = await _contract(owner["id"])
    _, round_ = await _second_version(api, contract)

    assert round_.requirement_check["status"] == "failed"
    assert [r["status"] for r in round_.requirement_results] == ["not_checked"]
    assert (await ContractDocument.get(contract.id)).compliance.status == StageStatus.DONE

    published = []

    async def _publish(job_type, job_id, contract_id):
        published.append(job_id)

    monkeypatch.setattr(owner_api, "publish_job", _publish)
    res = await api.post(f"/contract/{contract.id}/rounds/latest/requirements/retry")
    assert res.status_code == 202

    monkeypatch.setattr(rc, "_ask", lambda batch, clauses: [{
        "requirement_id": batch[0]["requirement_id"], "status": "met", "clause_id": "1",
        "quote": "The trial period is six months", "explanation": ""}])
    await jobs_service.run_requirement_check_job(published[0], str(contract.id))
    job = await ProcessingJob.get(published[0])
    assert job.status == JobStatus.COMPLETED
    round_ = await ReviewRound.get(round_.id)
    assert round_.requirement_check == {"status": "done"}
    assert [r["status"] for r in round_.requirement_results] == ["met"]


async def test_no_requirements_means_no_agent_call(api, monkeypatch):
    def _never(batch, clauses):
        raise AssertionError("called")

    monkeypatch.setattr(rc, "_ask", _never)
    owner = await register(api)
    contract = await _contract(owner["id"])
    await _check(contract.id)
    contract = await ContractDocument.get(contract.id)
    await api.patch(f"/contract/{contract.id}/clauses/1",
                    json={"text": "The trial period is six months.", "expected_version": contract.version})
    await _check(contract.id)
    round_ = await ReviewRound.find_one(ReviewRound.contract_id == str(contract.id))
    assert round_.requirement_check == {"status": "none"} and round_.requirement_results == []


async def test_retry_needs_an_editor_and_a_round(api, make_client):
    owner = await register(api)
    contract = await _contract(owner["id"])
    assert (await api.post(f"/contract/{contract.id}/rounds/latest/requirements/retry")).status_code == 404
    viewer_client = make_client()
    viewer = await register(viewer_client)
    await Membership(user_id=viewer["id"], org_id=contract.org_id, role=Role.VIEWER).insert()
    assert (await viewer_client.post(f"/contract/{contract.id}/rounds/latest/requirements/retry")).status_code == 403

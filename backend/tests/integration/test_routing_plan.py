"""The routing plan is written by the extraction job, shown on the contract
and goes stale on a content edit (FR-FIELD-02, #49). Extraction and the
router's model are stubbed."""
from app.exceptions import LLMUnavailable
from app.models.documentUploaded import ContractDocument
from app.models.job import JobStatus, JobType, ProcessingJob
from app.models.organization import Membership, Organization, Role
from app.services import jobs, law_coordinator
from app.services.law_coordinator import ClauseRouting, DomainScore
from app.services.segmenter import ClauseExtractionResult, ExtractedClause, ExtractionMethod
from tests.conftest import register


def _extraction(*args, **kwargs):
    return ClauseExtractionResult(
        clauses=[
            ExtractedClause(clause_id="1", text="Le salarié est soumis à une période d'essai de trois mois.", level=1),
            ExtractedClause(clause_id="2", text="Les parties élisent domicile à leurs adresses.", level=1),
        ],
        total_clauses=2, method=ExtractionMethod.NUMBERING, coverage=1.0,
    )


async def _contract(api):
    owner = await register(api)
    org = Organization(name="Acme", created_by=owner["id"])
    await org.insert()
    await Membership(user_id=owner["id"], org_id=str(org.id), role=Role.ADMIN).insert()
    contract = ContractDocument(file_name="c.txt", file_id="f", content="x", org_id=str(org.id),
                                created_by=owner["id"], category="Employment")
    await contract.insert()
    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.EXTRACT_CLAUSES)
    await job.insert()
    return contract, job


async def _run(contract, job, monkeypatch):
    monkeypatch.setattr(jobs, "extract_clauses", _extraction)
    monkeypatch.setattr(jobs, "_contract_jurisdictions", _no_jurisdictions)
    monkeypatch.setattr(jobs, "attach_clauses_snapshot", _noop)
    await jobs.run_extract_clauses_job(str(job.id), str(contract.id))


async def _no_jurisdictions(contract, clauses):
    return {"status": "failed", "error": "stub"}


async def _noop(*args, **kwargs):
    return None


async def test_plan_is_stored_shown_and_goes_stale_on_edit(api, monkeypatch):
    monkeypatch.setattr(law_coordinator, "classify", lambda clauses, reg: (
        [ClauseRouting(clause_id="2", domains=[DomainScore(slug="commercial", confidence=0.2)])], "router-test"))
    contract, job = await _contract(api)
    await _run(contract, job, monkeypatch)
    assert (await ProcessingJob.get(job.id)).status == JobStatus.COMPLETED

    body = (await api.get(f"/contract/{contract.id}")).json()
    plan = body["routing_plan"]
    assert plan["status"] == "done" and plan["stale"] is False and plan["model"] == "router-test"
    assert {e["domain"]: e["reason"] for e in plan["clauses"]["1"]} == {"civil": "base", "labor": "keyword"}
    # Unsure about clause 2: sent to the model's guess and the category's domain.
    assert {e["domain"] for e in plan["clauses"]["2"]} == {"civil", "commercial", "labor"}
    assert plan["low_confidence_clauses"] == ["2"] and plan["unrouted_clauses"] == []

    res = await api.put(f"/contract/{contract.id}", json={"content": "y", "expected_version": body["version"]})
    assert res.status_code == 200, res.text
    assert (await ContractDocument.get(contract.id)).routing_plan["stale"] is True


async def test_router_failure_is_recorded_not_a_base_only_plan(api, monkeypatch):
    def down(clauses, reg):
        raise LLMUnavailable("router down")

    monkeypatch.setattr(law_coordinator, "classify", down)
    contract, job = await _contract(api)
    await _run(contract, job, monkeypatch)
    assert (await ProcessingJob.get(job.id)).status == JobStatus.COMPLETED  # the clauses are good
    plan = (await ContractDocument.get(contract.id)).routing_plan
    assert plan["status"] == "failed" and "clauses" not in plan
    assert plan["error"]

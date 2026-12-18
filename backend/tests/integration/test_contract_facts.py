"""Contract facts in the compliance job (FR-LAW-13, #4): persisted with the
check, a failure recorded (never all-absent facts), stale after an edit,
visible behind the contract's role check. Agents are stubbed."""
import pytest

from app.exceptions import LLMTimeout
from app.models.documentUploaded import ContractDocument, StageStatus
from app.models.job import JobType, ProcessingJob
from app.models.organization import Membership, Organization, Role
from app.repositories.contract import ContractRepository
from app.services import jobs as jobs_service
from app.services.law_retrieval import LawContext
from tests.conftest import register
from tests.integration.test_pipeline_status import _perfect_result

CLAUSES = [{"clause_id": "3", "heading": "Essai", "text": "Période d'essai de trois (3) mois.", "level": 1}]
RECORD = {"version": 1, "schemas": ["CommonFacts", "EmploymentFacts"],
          "facts": {"EmploymentFacts": {"probation": {"value": {"amount": 3, "unit": "month"}, "status": "found",
                                                      "clause_id": "3", "source_quote": "trois (3) mois", "note": None}}},
          "counts": {"found": 1, "absent": 0, "unclear": 0, "downgraded": 0}}


@pytest.fixture(autouse=True)
def _stubs(monkeypatch):
    async def _resolve(clauses, qdrant, driver_factory, jurisdiction=None, **kw):
        return LawContext(jurisdiction="DZ", skipped="no DZ law is imported yet")

    async def _record(*args):
        return True

    monkeypatch.setattr(jobs_service, "resolve_law_context", _resolve)
    monkeypatch.setattr(jobs_service, "record_findings", _record)
    monkeypatch.setattr(jobs_service.TextDocumentProcessor, "_require_client", staticmethod(lambda: object()))
    monkeypatch.setattr(jobs_service, "check_compliance", lambda **kwargs: _perfect_result())


async def _run(contract):
    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.COMPLIANCE_CHECK)
    await job.insert()
    await jobs_service.run_compliance_check_job(str(job.id), str(contract.id))
    return await ContractDocument.get(contract.id)


async def test_facts_are_saved_with_the_check(db, monkeypatch):
    seen = {}

    def _extract(clauses, names):
        seen.update(clauses=clauses, names=names)
        return RECORD

    monkeypatch.setattr(jobs_service, "extract_facts", _extract)
    contract = ContractDocument(file_name="cdi.txt", file_id="f", content="v1", category="Employment", clauses=CLAUSES)
    await contract.insert()

    updated = await _run(contract)
    assert updated.compliance.status == StageStatus.DONE
    assert updated.facts["status"] == "done" and updated.facts["stale"] is False
    assert updated.facts["facts"] == RECORD["facts"] and updated.facts["contract_version"] == contract.version
    assert seen["names"] == ["CommonFacts", "EmploymentFacts"]
    assert seen["clauses"] == [{"clause_id": "3", "heading": "Essai", "text": "Période d'essai de trois (3) mois."}]


async def test_a_facts_failure_is_recorded_and_the_check_still_finishes(db, monkeypatch):
    def _timeout(clauses, names):
        raise LLMTimeout("FactExtractor timed out")

    monkeypatch.setattr(jobs_service, "extract_facts", _timeout)
    contract = ContractDocument(file_name="c.txt", file_id="f", content="v1", clauses=CLAUSES)
    await contract.insert()

    updated = await _run(contract)
    assert updated.compliance.status == StageStatus.DONE
    assert updated.facts["status"] == "failed" and updated.facts["error"] == "FactExtractor timed out"
    assert "facts" not in updated.facts  # never an all-absent record


async def test_the_default_test_stub_never_reaches_a_model(db):
    contract = ContractDocument(file_name="c.txt", file_id="f", content="v1", clauses=CLAUSES)
    await contract.insert()
    updated = await _run(contract)
    assert updated.facts["status"] == "failed" and updated.facts["error"] == "no LLM in tests"


async def test_facts_go_stale_when_the_text_changes(db):
    contract = ContractDocument(file_name="c.txt", file_id="f", content="v1", clauses=CLAUSES,
                                facts={**RECORD, "status": "done", "stale": False})
    await contract.insert()
    await ContractRepository.update_clause(contract.id, "3", "Période d'essai de six (6) mois.")
    assert (await ContractDocument.get(contract.id)).facts["stale"] is True

    other = ContractDocument(file_name="d.txt", file_id="f", content="v1", clauses=CLAUSES,
                             facts={**RECORD, "status": "done", "stale": False})
    await other.insert()
    await ContractRepository.update_contract(other.id, content="v2")
    assert (await ContractDocument.get(other.id)).facts["stale"] is True


async def test_facts_are_returned_with_the_contract_behind_its_role_check(api, make_client):
    owner = await register(api)
    org = Organization(name="Acme", created_by=owner["id"])
    await org.insert()
    await Membership(user_id=owner["id"], org_id=str(org.id), role=Role.VIEWER).insert()
    contract = ContractDocument(file_name="c.txt", file_id="f", content="v1", org_id=str(org.id), created_by=owner["id"],
                                clauses=CLAUSES, facts={**RECORD, "status": "done", "stale": False})
    await contract.insert()

    res = await api.get(f"/contract/{contract.id}")
    assert res.status_code == 200 and res.json()["facts"]["facts"] == RECORD["facts"]

    async with make_client() as stranger:
        await register(stranger)
        assert (await stranger.get(f"/contract/{contract.id}")).status_code in (403, 404)

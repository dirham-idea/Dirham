"""FR-COMP-09 (#18): jurisdictions read in the extraction job (extractor
stubbed), shown on the contract, stale on a content change, editable, and
compared with the selected policies on a check."""
import pytest

from app.models.documentUploaded import ContractDocument, StageStatus
from app.models.job import JobType, ProcessingJob
from app.models.organization import Membership, Organization, Role
from app.models.policy import PoStatus, Template
from app.services import jobs as jobs_service
from app.services.compliance_check import ComplianceCheckResult, ComplianceMetrics
from app.services.law_retrieval import LawContext
from tests.conftest import register

TEXT = "Le présent contrat est régi par le droit algérien."


def _found(value, quote=TEXT):
    return {"value": value, "status": "found", "clause_id": "1", "source_quote": quote}


RECORD = {"facts": {"JurisdictionFacts": {
    "governing_law": _found("DZ"),
    "parties": _found([{"name": "Batimed", "country": "DZ"}, {"name": "Siemens AG", "country": "DE"}]),
    "place_of_performance": {"value": None, "status": "absent", "clause_id": None, "source_quote": None},
    "forum": {"value": None, "status": "absent", "clause_id": None, "source_quote": None},
}}}


class _Clause:
    def model_dump(self):
        return {"clause_id": "1", "text": TEXT, "level": 1}


class _Result:
    clauses = [_Clause()]
    category = None

    class method:
        value = "numbering"

    coverage = 1.0


@pytest.fixture
def stubs(monkeypatch):
    seen = {}

    def _extract(clauses, names, role="primary", reasoning=None, extra=()):
        seen.update(names=names, role=role)
        return RECORD

    monkeypatch.setattr(jobs_service, "extract_clauses", lambda content, classify=True: _Result())
    monkeypatch.setattr(jobs_service, "extract_facts", _extract)
    return seen


async def _contract(owner_id):
    org = Organization(name="Acme", created_by=owner_id)
    await org.insert()
    await Membership(user_id=owner_id, org_id=str(org.id), role=Role.ADMIN).insert()
    contract = ContractDocument(file_name="c.txt", file_id="f", content=TEXT, org_id=str(org.id), created_by=owner_id)
    await contract.insert()
    return contract


async def _extract_job(contract_id):
    job = ProcessingJob(contract_id=str(contract_id), job_type=JobType.EXTRACT_CLAUSES)
    await job.insert()
    await jobs_service.run_extract_clauses_job(str(job.id), str(contract_id))


async def test_jurisdictions_are_read_shown_and_go_stale(api, stubs):
    owner = await register(api)
    contract = await _contract(owner["id"])
    await _extract_job(contract.id)
    assert stubs == {"names": ["JurisdictionFacts"], "role": "fast"}

    body = (await api.get(f"/contract/{contract.id}")).json()
    record = body["jurisdictions"]
    assert record["status"] == "done" and record["stale"] is False
    assert record["values"]["governing_law"]["value"] == "DZ"
    assert [p["country"] for p in record["values"]["parties"]["value"]] == ["DZ", "DE"]

    res = await api.put(f"/contract/{contract.id}", json={"content": TEXT + " Modifié.", "expected_version": body["version"]})
    assert res.status_code == 200, res.text
    assert (await ContractDocument.get(contract.id)).jurisdictions["stale"] is True


async def test_extraction_failure_is_recorded_not_absent(api, monkeypatch):
    from app.exceptions import LLMUnavailable

    def _down(*args, **kwargs):
        raise LLMUnavailable("down")

    monkeypatch.setattr(jobs_service, "extract_clauses", lambda content, classify=True: _Result())
    monkeypatch.setattr(jobs_service, "extract_facts", _down)
    owner = await register(api)
    contract = await _contract(owner["id"])
    await _extract_job(contract.id)
    stored = await ContractDocument.get(contract.id)
    assert stored.extraction.status == StageStatus.DONE
    assert stored.jurisdictions["status"] == "failed" and "values" not in stored.jurisdictions


async def test_editor_value_survives_a_new_extraction(api, make_client, stubs):
    owner = await register(api)
    contract = await _contract(owner["id"])
    await _extract_job(contract.id)
    res = await api.patch(f"/contract/{contract.id}/jurisdictions", json={"field": "governing_law", "value": "France"})
    assert res.status_code == 200 and res.json()["values"]["governing_law"]["value"] == "FR"
    assert (await api.patch(f"/contract/{contract.id}/jurisdictions",
                            json={"field": "governing_law", "value": "Atlantis"})).status_code == 400
    await _extract_job(contract.id)
    stored = await ContractDocument.get(contract.id)
    assert stored.jurisdictions["values"]["governing_law"]["value"] == "FR"
    assert stored.jurisdictions["user_set"] == ["governing_law"]

    viewer = make_client()
    v = await register(viewer)
    await Membership(user_id=v["id"], org_id=contract.org_id, role=Role.VIEWER).insert()
    assert (await viewer.patch(f"/contract/{contract.id}/jurisdictions",
                               json={"field": "forum", "value": None})).status_code == 403


async def test_uncovered_jurisdiction_forces_review(api, monkeypatch, stubs):
    owner = await register(api)
    contract = await _contract(owner["id"])
    await _extract_job(contract.id)
    policy = await Template(name="Algeria rules", country="Algeria", policy_type="Finance", status=PoStatus.ACTIVE,
                            created_by="a@b.c", clauses=[]).insert()

    async def _resolve(policy_ids, clauses):
        return "[Policy: Algeria rules | c | Finance - Algeria | for contract clause(s) 1] t: x"

    async def _law(*args, **kwargs):
        return LawContext(jurisdiction="DZ", skipped="no DZ law is imported yet")

    async def _record(*args, **kwargs):
        return True

    def _check(**kwargs):
        return ComplianceCheckResult(
            findings=[], metrics=ComplianceMetrics(
                overall_score=1.0, completeness_score=1.0, total_findings=0, critical_count=0, high_count=0,
                medium_count=0, low_count=0, domains_analyzed=[], missing_critical_clauses=[]),
            contract_id="x", agents_used=[], failed_checks=[], executive_summary="Clean.", recommendation="APPROVE",
            required_actions=[], policy_check={"selected": 1, "citations_removed": 0},
        )

    monkeypatch.setattr(jobs_service, "resolve_policy_context", _resolve)
    monkeypatch.setattr(jobs_service, "resolve_law_context", _law)
    monkeypatch.setattr(jobs_service, "record_findings", _record)
    monkeypatch.setattr(jobs_service.TextDocumentProcessor, "_require_client", staticmethod(lambda: object()))
    monkeypatch.setattr(jobs_service, "check_compliance", _check)

    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.COMPLIANCE_CHECK, policy_ids=[str(policy.id)])
    await job.insert()
    await jobs_service.run_compliance_check_job(str(job.id), str(contract.id))

    stored = await ContractDocument.get(contract.id)
    assert stored.policy_check["coverage_gaps"] == ["DE"]
    assert stored.recommendation == "REVIEW_REQUIRED"
    assert stored.executive_summary.endswith("Not checked against: DE.")

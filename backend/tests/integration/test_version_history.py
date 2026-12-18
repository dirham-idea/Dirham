"""FR-REV-02 (#77): each version keeps its clauses and each check its
analysis, instead of the next check overwriting them. Agents, law retrieval
and the graph write are stubbed at their boundary."""
import pytest

from app.models.contract_analysis import ContractAnalysis
from app.models.contract_version import ContractVersion
from app.models.documentUploaded import ContractDocument, StageStatus
from app.models.job import JobType, ProcessingJob
from app.models.organization import Membership, Organization, Role
from app.services import jobs as jobs_service
from app.services.compliance_check import ComplianceCheckResult, ComplianceMetrics
from app.services.law_retrieval import LawContext
from app.services.versioning import clause_text_hash
from tests.conftest import register


def _result(summary: str, score: float) -> ComplianceCheckResult:
    return ComplianceCheckResult(
        findings=[],
        metrics=ComplianceMetrics(
            overall_score=score, completeness_score=1.0, total_findings=0, critical_count=0,
            high_count=0, medium_count=0, low_count=0, domains_analyzed=[], missing_critical_clauses=[],
        ),
        contract_id="x", agents_used=[], failed_checks=[], executive_summary=summary,
        recommendation="REVIEW", required_actions=[],
    )


@pytest.fixture(autouse=True)
def _no_law(monkeypatch):
    async def _resolve(clauses, qdrant, driver_factory, jurisdiction=None, **kw):
        return LawContext(jurisdiction="DZ", skipped="no DZ law is imported yet")

    async def _record(*args, **kwargs):
        return True

    monkeypatch.setattr(jobs_service, "resolve_law_context", _resolve)
    monkeypatch.setattr(jobs_service, "record_findings", _record)
    monkeypatch.setattr(jobs_service.TextDocumentProcessor, "_require_client", staticmethod(lambda: object()))


async def _org_contract(owner_id: str) -> ContractDocument:
    org = Organization(name="Acme", created_by=owner_id)
    await org.insert()
    await Membership(user_id=owner_id, org_id=str(org.id), role=Role.ADMIN).insert()
    contract = ContractDocument(
        file_name="nda.txt", file_id="f1", content="Article 1. Old.", org_id=str(org.id), created_by=owner_id,
        clauses=[{"clause_id": "1", "heading": "Term", "text": "Old text.", "level": 1}],
    )
    contract.extraction.status = StageStatus.DONE
    await contract.insert()
    return contract


async def _check(contract, monkeypatch, summary, score):
    monkeypatch.setattr(jobs_service, "check_compliance", lambda **kwargs: _result(summary, score))
    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.COMPLIANCE_CHECK)
    await job.insert()
    await jobs_service.run_compliance_check_job(str(job.id), str(contract.id))
    return job


async def test_two_successive_checks_keep_two_analyses(api, monkeypatch):
    owner = await register(api)
    contract = await _org_contract(owner["id"])

    first = await _check(contract, monkeypatch, "First check.", 0.4)
    second = await _check(contract, monkeypatch, "Second check.", 0.8)

    analyses = await ContractAnalysis.find(ContractAnalysis.contract_id == str(contract.id)).sort("checked_at").to_list()
    assert [a.executive_summary for a in analyses] == ["First check.", "Second check."]
    assert [a.job_id for a in analyses] == [str(first.id), str(second.id)]
    assert analyses[0].compliance_score == 0.4 and analyses[0].org_id == contract.org_id
    # The contract still shows the latest analysis.
    assert (await ContractDocument.get(contract.id)).executive_summary == "Second check."

    body = (await api.get(f"/contract/{contract.id}/versions/{contract.version}")).json()
    assert body["analysis"]["executive_summary"] == "Second check."
    assert body["analyses_count"] == 2


async def test_clause_save_records_a_snapshot_with_the_new_text_hash(api):
    owner = await register(api)
    contract = await _org_contract(owner["id"])

    res = await api.patch(
        f"/contract/{contract.id}/clauses/1", json={"text": "New text.", "expected_version": contract.version}
    )
    assert res.status_code == 200, res.text

    entry = await ContractVersion.find_one(ContractVersion.contract_id == str(contract.id))
    assert entry.clauses_snapshot[0].clause_id == "1"
    assert entry.clauses_snapshot[0].text == "New text."
    assert entry.clauses_snapshot[0].text_hash == clause_text_hash("New text.")

    body = (await api.get(f"/contract/{contract.id}/versions/{entry.version}")).json()
    assert body["clauses_snapshot"][0]["text_hash"] == clause_text_hash("New text.")
    assert body["analysis"] is None


async def test_extraction_snapshots_the_version_and_creates_its_record(db, monkeypatch):
    class _Clause:
        def model_dump(self):
            return {"clause_id": "1", "heading": None, "text": "Extracted text.", "level": 1}

    class _Result:
        clauses = [_Clause()]
        category = None

        class method:
            value = "numbering"

        coverage = 1.0

    monkeypatch.setattr(jobs_service, "extract_clauses", lambda content, classify=True: _Result())
    contract = ContractDocument(file_name="nda.txt", file_id="f1", content="Article 1. Extracted text.", created_by="u1")
    await contract.insert()
    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.EXTRACT_CLAUSES)
    await job.insert()

    await jobs_service.run_extract_clauses_job(str(job.id), str(contract.id))

    entry = await ContractVersion.find_one(ContractVersion.contract_id == str(contract.id))
    assert entry.version == contract.version and entry.source == "extraction"
    assert entry.clauses_snapshot[0].text_hash == clause_text_hash("Extracted text.")

    # A second extraction of the same version updates that record, not a new one.
    await jobs_service.run_extract_clauses_job(str(job.id), str(contract.id))
    assert await ContractVersion.find(ContractVersion.contract_id == str(contract.id)).count() == 1


async def test_old_version_without_snapshot_loads_fine(api):
    owner = await register(api)
    contract = await _org_contract(owner["id"])
    contract.version = 3
    await contract.save()
    await ContractVersion(contract_id=str(contract.id), version=2, content_hash="h", author_id=owner["id"]).insert()

    body = (await api.get(f"/contract/{contract.id}/versions/2")).json()
    assert body["version"] == 2 and body["clauses_snapshot"] is None and body["analysis"] is None

    # A version number with no record at all (e.g. a status change) still loads.
    body = (await api.get(f"/contract/{contract.id}/versions/1")).json()
    assert body["version"] == 1 and body["record"] is None and body["clauses_snapshot"] is None

    listed = (await api.get(f"/contract/{contract.id}/versions")).json()
    assert listed[0]["version"] == 2


async def test_version_read_is_scoped_and_bounded(api, make_client):
    owner = await register(api)
    contract = await _org_contract(owner["id"])
    viewer_client = make_client()
    viewer = await register(viewer_client)
    await Membership(user_id=viewer["id"], org_id=contract.org_id, role=Role.VIEWER).insert()
    outsider_client = make_client()
    await register(outsider_client)

    assert (await viewer_client.get(f"/contract/{contract.id}/versions/1")).status_code == 200
    assert (await outsider_client.get(f"/contract/{contract.id}/versions/1")).status_code == 403
    assert (await api.get(f"/contract/{contract.id}/versions/0")).status_code == 404
    assert (await api.get(f"/contract/{contract.id}/versions/{contract.version + 1}")).status_code == 404

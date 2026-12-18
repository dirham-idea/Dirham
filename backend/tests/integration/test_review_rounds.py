"""FR-REV-03/04 (#78): the compliance job reconciles each new version's
analysis with the previous one. Agents, law retrieval and the graph write are
stubbed at their boundary; the reconciliation itself is real."""
import pytest

from app.models.contract_analysis import ContractAnalysis
from app.models.documentUploaded import ContractDocument, StageStatus
from app.models.job import JobType, ProcessingJob
from app.models.organization import Membership, Organization, Role
from app.models.review_round import ReviewRound
from app.services import jobs as jobs_service
from app.services.compliance_check import (
    AffectedClause, AnalysisSource, ComplianceCheckResult, ComplianceDomain, ComplianceFinding,
    ComplianceMetrics, FindingType, ImpactLevel, Severity,
)
from app.services.law_retrieval import LawContext
from tests.conftest import register


def _finding(fid: str, clause_id: str, title: str) -> ComplianceFinding:
    return ComplianceFinding(
        finding_id=fid, finding_type=FindingType.WEAK_PROVISION, domain=ComplianceDomain.LEGAL,
        severity=Severity.HIGH, impact=ImpactLevel.SIGNIFICANT, confidence_score=0.9,
        title=title, description=title, affected_clauses=[AffectedClause(clause_id=clause_id)],
        source=AnalysisSource.COMPLIANCE_AGENT,
    )


def _result(findings) -> ComplianceCheckResult:
    return ComplianceCheckResult(
        findings=findings,
        metrics=ComplianceMetrics(
            overall_score=0.5, completeness_score=1.0, total_findings=len(findings), critical_count=0,
            high_count=len(findings), medium_count=0, low_count=0, domains_analyzed=[], missing_critical_clauses=[],
        ),
        contract_id="x", agents_used=[], failed_checks=[], executive_summary="s", recommendation="REVIEW",
        required_actions=[],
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


async def _contract(owner_id: str) -> ContractDocument:
    org = Organization(name="Acme", created_by=owner_id)
    await org.insert()
    await Membership(user_id=owner_id, org_id=str(org.id), role=Role.ADMIN).insert()
    contract = ContractDocument(
        file_name="cdd.txt", file_id="f1", content="...", org_id=str(org.id), created_by=owner_id,
        clauses=[
            {"clause_id": "1", "heading": "Trial", "text": "The trial period is twelve months.", "level": 1},
            {"clause_id": "2", "heading": "Hours", "text": "Weekly working hours are forty-eight.", "level": 1},
        ],
    )
    contract.extraction.status = StageStatus.DONE
    await contract.insert()
    return contract


async def _check(contract_id, monkeypatch, findings):
    monkeypatch.setattr(jobs_service, "check_compliance", lambda **kwargs: _result(findings))
    job = ProcessingJob(contract_id=str(contract_id), job_type=JobType.COMPLIANCE_CHECK)
    await job.insert()
    await jobs_service.run_compliance_check_job(str(job.id), str(contract_id))


async def test_clause_fix_then_recheck_resolves_fixed_and_carries_untouched(api, monkeypatch):
    owner = await register(api)
    contract = await _contract(owner["id"])

    await _check(contract.id, monkeypatch, [
        _finding("COMP-001", "1", "Trial period too long"),
        _finding("COMP-002", "2", "Hours above the legal week"),
    ])
    assert await ReviewRound.find(ReviewRound.contract_id == str(contract.id)).count() == 0  # nothing to compare yet

    res = await api.patch(
        f"/contract/{contract.id}/clauses/1",
        json={"text": "The trial period is six months.", "expected_version": contract.version},
    )
    assert res.status_code == 200, res.text

    # The agent runs freely on v2 and numbers its findings differently.
    await _check(contract.id, monkeypatch, [_finding("COMP-001", "2", "Hours above the legal week")])

    round_ = await ReviewRound.find_one(ReviewRound.contract_id == str(contract.id))
    assert round_.status == "done" and round_.comparable
    assert (round_.from_version, round_.to_version) == (contract.version, contract.version + 1)
    statuses = {f["status"]: f for f in round_.findings}
    assert statuses["resolved"]["previous_finding_id"] == "COMP-001"
    assert statuses["resolved"]["addressed_in_version"] == contract.version + 1
    assert statuses["carried"]["previous_finding_id"] == "COMP-002"
    assert statuses["carried"]["finding_id"] == "COMP-001"
    assert round_.counts == {"resolved": 1, "carried": 1}
    assert round_.unrequested_changes == []  # the only change fixed a finding
    assert [c["kind"] for c in round_.clause_changes if c["kind"] != "unchanged"] == ["modified"]

    body = (await api.get(f"/contract/{contract.id}/versions/{round_.to_version}")).json()
    assert body["round"]["counts"] == {"resolved": 1, "carried": 1}
    assert (await api.get(f"/contract/{contract.id}/versions/{round_.from_version}")).json()["round"] is None

    stored = await ContractDocument.get(contract.id)
    assert stored.risks[0]["fingerprint"] == statuses["carried"]["fingerprint"]


async def test_previous_analysis_without_snapshot_makes_every_finding_new(api, monkeypatch):
    owner = await register(api)
    contract = await _contract(owner["id"])
    await ContractAnalysis(contract_id=str(contract.id), version=contract.version, findings=[]).insert()
    contract.version += 1
    await contract.save()

    await _check(contract.id, monkeypatch, [_finding("COMP-001", "2", "Hours above the legal week")])

    round_ = await ReviewRound.find_one(ReviewRound.contract_id == str(contract.id))
    assert not round_.comparable and "No previous analysis to compare" in round_.reason
    assert [f["status"] for f in round_.findings] == ["new"]


async def test_reconciliation_bug_is_stored_as_failed_round_not_a_failed_check(api, monkeypatch):
    owner = await register(api)
    contract = await _contract(owner["id"])
    await _check(contract.id, monkeypatch, [])
    contract = await ContractDocument.get(contract.id)
    contract.version += 1
    await contract.save()

    async def _boom(analysis, addressed=None):
        raise RuntimeError("reconciliation exploded")

    monkeypatch.setattr(jobs_service, "record_review_round", _boom)
    await _check(contract.id, monkeypatch, [])

    assert (await ContractDocument.get(contract.id)).compliance.status == StageStatus.DONE
    round_ = await ReviewRound.find_one(ReviewRound.contract_id == str(contract.id))
    assert round_.status == "failed" and "exploded" in round_.error


async def test_returning_finding_is_a_regression(api, monkeypatch):
    owner = await register(api)
    contract = await _contract(owner["id"])
    hours = [_finding("COMP-001", "2", "Hours above the legal week")]
    original = "Weekly working hours are forty-eight."

    await _check(contract.id, monkeypatch, hours)
    # v2 fixes clause 2 and the finding goes; v3 puts the old wording back.
    for text, findings in (("Weekly working hours are forty.", []), (original, hours)):
        contract = await ContractDocument.get(contract.id)
        res = await api.patch(
            f"/contract/{contract.id}/clauses/2", json={"text": text, "expected_version": contract.version}
        )
        assert res.status_code == 200, res.text
        await _check(contract.id, monkeypatch, findings)

    rounds = await ReviewRound.find(ReviewRound.contract_id == str(contract.id)).sort("computed_at").to_list()
    assert [f["status"] for f in rounds[0].findings] == ["resolved"]
    assert [f["status"] for f in rounds[1].findings] == ["regression"]


async def test_finding_not_reported_on_an_unchanged_clause_needs_review(api, monkeypatch):
    owner = await register(api)
    contract = await _contract(owner["id"])
    await _check(contract.id, monkeypatch, [_finding("COMP-001", "2", "Hours above the legal week")])
    contract = await ContractDocument.get(contract.id)
    res = await api.patch(  # an edit elsewhere; clause 2 stays word for word
        f"/contract/{contract.id}/clauses/1",
        json={"text": "The trial period is six months.", "expected_version": contract.version},
    )
    assert res.status_code == 200, res.text
    await _check(contract.id, monkeypatch, [])

    round_ = await ReviewRound.find_one(ReviewRound.contract_id == str(contract.id))
    assert [f["status"] for f in round_.findings] == ["needs_review"]

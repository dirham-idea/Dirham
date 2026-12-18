"""FR-REV-05/06 (#79): owner decisions and requirements through the API,
and decisions following a contract into its next version. Agents and law
retrieval are stubbed at their boundary."""
import pytest

from app.models.activity import ActivityLog
from app.models.documentUploaded import ContractDocument, StageStatus
from app.models.job import JobType, ProcessingJob
from app.models.organization import Membership, Organization, Role
from app.models.owner_feedback import FindingDecision
from app.models.review_round import ReviewRound
from app.services import jobs as jobs_service
from app.services.compliance_check import (
    AffectedClause, AnalysisSource, ComplianceCheckResult, ComplianceDomain, ComplianceFinding,
    ComplianceMetrics, FindingType, ImpactLevel, LawReference, Severity,
)
from app.services.law_retrieval import LawContext
from tests.conftest import register


def _finding(fid, clause_id, title, verdict=None):
    return ComplianceFinding(
        finding_id=fid, finding_type=FindingType.WEAK_PROVISION, domain=ComplianceDomain.LEGAL,
        severity=Severity.HIGH, impact=ImpactLevel.SIGNIFICANT, confidence_score=0.9, title=title,
        description=title, affected_clauses=[AffectedClause(clause_id=clause_id)],
        law_references=[LawReference(article_id="DZ-LOI-90-11-art-18")], source=AnalysisSource.COMPLIANCE_AGENT,
        legal_verdict=verdict,
    )


def _result(findings):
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


async def _contract(owner_id):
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


async def _fp(contract_id, clause_id):
    contract = await ContractDocument.get(contract_id)
    return next(f["fingerprint"] for f in contract.risks if f["affected_clauses"][0]["clause_id"] == clause_id)


async def test_dismissing_decision_requires_a_justification(api, monkeypatch):
    owner = await register(api)
    contract = await _contract(owner["id"])
    await _check(contract.id, monkeypatch, [_finding("COMP-001", "2", "Hours above the legal week")])
    fp = await _fp(contract.id, "2")

    res = await api.put(f"/contract/{contract.id}/findings/{fp}/decision", json={"decision": "false_positive"})
    assert res.status_code == 400
    res = await api.put(f"/contract/{contract.id}/findings/{fp}/decision", json={"decision": "must_fix"})
    assert res.status_code == 200, res.text
    res = await api.put(
        f"/contract/{contract.id}/findings/{fp}/decision",
        json={"decision": "acceptable", "justification": "Agreed against a higher salary."},
    )
    assert res.status_code == 200 and res.json()["decision"] == "acceptable"
    assert await FindingDecision.find(FindingDecision.contract_id == str(contract.id)).count() == 1

    log = await ActivityLog.find(ActivityLog.action_type == "finding.decision_recorded").sort("-created_at").first_or_none()
    assert log.metadata["decision"] == "acceptable" and "justification" not in log.metadata

    assert (await api.put(f"/contract/{contract.id}/findings/unknown/decision", json={"decision": "must_fix"})).status_code == 404

    assert (await api.delete(f"/contract/{contract.id}/findings/{fp}/decision")).status_code == 200
    assert (await api.get(f"/contract/{contract.id}/decisions")).json()["decisions"] == []
    assert (await api.delete(f"/contract/{contract.id}/findings/{fp}/decision")).status_code == 404


async def test_dismissed_finding_is_still_returned_with_its_verdict(api, monkeypatch):
    owner = await register(api)
    contract = await _contract(owner["id"])
    await _check(contract.id, monkeypatch, [_finding("LAW-001", "2", "Hours above the legal week", verdict="void")])
    fp = await _fp(contract.id, "2")
    await api.put(
        f"/contract/{contract.id}/findings/{fp}/decision",
        json={"decision": "false_positive", "justification": "Shift work exemption applies."},
    )

    risks = (await api.get(f"/contract/{contract.id}")).json()["risks"]
    assert risks[0]["legal_verdict"] == "void" and risks[0]["severity"] == "high"
    decisions = (await api.get(f"/contract/{contract.id}/decisions")).json()["decisions"]
    assert decisions[0]["fingerprint"] == fp and decisions[0]["author_name"]


async def test_decision_is_carried_only_on_a_carried_finding(api, monkeypatch):
    owner = await register(api)
    contract = await _contract(owner["id"])
    await _check(contract.id, monkeypatch, [
        _finding("COMP-001", "1", "Trial period too long"),
        _finding("COMP-002", "2", "Hours above the legal week"),
    ])
    for clause_id in ("1", "2"):
        fp = await _fp(contract.id, clause_id)
        res = await api.put(
            f"/contract/{contract.id}/findings/{fp}/decision",
            json={"decision": "acceptable", "justification": "Business trade-off."},
        )
        assert res.status_code == 200

    # Clause 1 changes; clause 2 does not. Both findings are reported again.
    contract = await ContractDocument.get(contract.id)
    res = await api.patch(
        f"/contract/{contract.id}/clauses/1",
        json={"text": "The trial period is eleven months.", "expected_version": contract.version},
    )
    assert res.status_code == 200
    await _check(contract.id, monkeypatch, [
        _finding("COMP-009", "1", "Trial period too long"),
        _finding("COMP-010", "2", "Hours above the legal week"),
    ])

    round_ = await ReviewRound.find_one(ReviewRound.contract_id == str(contract.id))
    by_status = {f["status"]: f for f in round_.findings}
    assert by_status["carried"]["decision_carried"] is True
    assert by_status["persisting"]["decision_carried"] is False
    assert by_status["persisting"]["previous_decision"] == "acceptable"  # shown, to decide again

    decisions = (await api.get(f"/contract/{contract.id}/decisions")).json()
    assert decisions["version"] == round_.to_version
    assert [d["fingerprint"] for d in decisions["decisions"]] == [by_status["carried"]["fingerprint"]]
    assert decisions["decisions"][0]["carried_from_version"] == round_.from_version


async def test_viewer_cannot_decide_or_write_requirements(api, make_client, monkeypatch):
    owner = await register(api)
    contract = await _contract(owner["id"])
    await _check(contract.id, monkeypatch, [_finding("COMP-001", "2", "Hours above the legal week")])
    fp = await _fp(contract.id, "2")
    viewer_client = make_client()
    viewer = await register(viewer_client)
    await Membership(user_id=viewer["id"], org_id=contract.org_id, role=Role.VIEWER).insert()
    outsider_client = make_client()
    await register(outsider_client)

    assert (await viewer_client.put(
        f"/contract/{contract.id}/findings/{fp}/decision", json={"decision": "must_fix"})).status_code == 403
    assert (await viewer_client.post(
        f"/contract/{contract.id}/requirements", json={"target_clause_id": "2", "expected": "40 hours."})).status_code == 403
    assert (await viewer_client.get(f"/contract/{contract.id}/decisions")).status_code == 200
    assert (await outsider_client.get(f"/contract/{contract.id}/requirements")).status_code == 403


async def test_requirements_crud_and_validation(api, make_client):
    owner = await register(api)
    contract = await _contract(owner["id"])

    bad = await api.post(f"/contract/{contract.id}/requirements", json={"expected": "No target."})
    assert bad.status_code == 400
    bad = await api.post(
        f"/contract/{contract.id}/requirements",
        json={"target_clause_id": "2", "expected": "40 hours.", "bound": {"fact": "nope", "op": "<=", "value": 40}},
    )
    assert bad.status_code == 400

    res = await api.post(f"/contract/{contract.id}/requirements", json={"target_clause_id": "2", "expected": "40 hours."})
    assert res.status_code == 201, res.text
    req = res.json()
    assert req["for_version"] == contract.version + 1

    res = await api.patch(
        f"/contract/{contract.id}/requirements/{req['id']}", json={"target_topic": "working time", "expected": "35 hours."}
    )
    assert res.status_code == 200 and res.json()["target_topic"] == "working time"
    assert res.json()["target_clause_id"] is None

    other = await _contract(owner["id"])
    assert (await api.delete(f"/contract/{other.id}/requirements/{req['id']}")).status_code == 404

    assert len((await api.get(f"/contract/{contract.id}/requirements")).json()) == 1
    assert (await api.delete(f"/contract/{contract.id}/requirements/{req['id']}")).status_code == 200
    assert (await api.get(f"/contract/{contract.id}/requirements")).json() == []


async def test_change_on_a_required_clause_is_not_unrequested(api, monkeypatch):
    owner = await register(api)
    contract = await _contract(owner["id"])
    await _check(contract.id, monkeypatch, [])
    contract = await ContractDocument.get(contract.id)
    await api.post(f"/contract/{contract.id}/requirements", json={"target_clause_id": "2", "expected": "40 hours."})

    res = await api.patch(
        f"/contract/{contract.id}/clauses/2",
        json={"text": "Weekly working hours are forty.", "expected_version": contract.version},
    )
    assert res.status_code == 200
    await _check(contract.id, monkeypatch, [])

    round_ = await ReviewRound.find_one(ReviewRound.contract_id == str(contract.id))
    assert [c["kind"] for c in round_.clause_changes if c["kind"] != "unchanged"] == ["modified"]
    assert round_.unrequested_changes == []

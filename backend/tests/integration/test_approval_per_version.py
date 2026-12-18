"""FR-REV-07/08 (#81): approvals are decided per version, a new version
supersedes them, an org may require decisions on critical findings, and the
round report reads the stored round. MinIO and the publisher are stubbed."""
import pytest

from app.api import contract as contract_api
from app.minio import DocumentBucket
from app.models.approval import Approval, ApprovalStatus
from app.models.contract_analysis import ContractAnalysis
from app.models.job import JobStatus, ProcessingJob
from app.models.documentUploaded import ContractDocument, ContractStatus, StageStatus
from app.models.organization import Membership, Organization, Role
from app.models.owner_feedback import FindingDecision
from app.models.review_round import ReviewRound
from tests.conftest import register


@pytest.fixture(autouse=True)
def _stubs(monkeypatch):
    async def fake_put(self, file, object_name=None):
        return object_name

    async def fake_publish(job_type, job_id, contract_id):
        return None

    monkeypatch.setattr(DocumentBucket, "put", fake_put)
    monkeypatch.setattr(contract_api, "publish_job", fake_publish)


async def _setup(api, make_client):
    owner = await register(api)
    org = Organization(name="Acme", created_by=owner["id"])
    await org.insert()
    await Membership(user_id=owner["id"], org_id=str(org.id), role=Role.ADMIN).insert()
    reviewer_client = make_client()
    reviewer = await register(reviewer_client)
    await Membership(user_id=reviewer["id"], org_id=str(org.id), role=Role.VIEWER).insert()
    contract = ContractDocument(
        file_name="v1.pdf", file_id="f1", content="Article 1. Text.", status=ContractStatus.UNDER_REVIEW,
        org_id=str(org.id), created_by=owner["id"], clauses=[{"clause_id": "1", "text": "Text.", "level": 1}],
    )
    contract.extraction.status = StageStatus.DONE
    contract.compliance.status = StageStatus.DONE
    await contract.insert()
    return contract, reviewer, reviewer_client


async def _upload(api, contract_id):
    contract = await ContractDocument.get(contract_id)
    res = await api.post(f"/contract/{contract_id}/versions",
                         data={"expected_version": str(contract.version)},
                         files={"file": ("next.pdf", b"next", "application/pdf")})
    assert res.status_code == 202, res.text
    # The queued extraction would run in the worker; finish it here so the
    # next upload is not refused as "a job is already running".
    await ProcessingJob.find(ProcessingJob.contract_id == str(contract_id)).update_many(
        {"$set": {"status": JobStatus.COMPLETED.value}}
    )
    return res.json()


async def test_approval_on_v2_is_superseded_by_v3(api, make_client):
    contract, reviewer, reviewer_client = await _setup(api, make_client)
    await _upload(api, contract.id)  # v2
    v2 = (await ContractDocument.get(contract.id)).version

    res = await api.post(f"/contract/{contract.id}/approval/assign", json={"reviewer_id": reviewer["id"]})
    assert res.status_code == 200 and res.json()["version"] == v2
    res = await reviewer_client.put(f"/contract/{contract.id}/approval/decide", json={"status": "approved"})
    assert res.status_code == 200 and res.json()["status"] == "approved"

    body = await _upload(api, contract.id)  # v3
    assert body["approvals_superseded"] == 1
    approval = await Approval.find_one(Approval.contract_id == str(contract.id))
    assert approval.status == ApprovalStatus.SUPERSEDED and approval.superseded_by_version == body["version"]
    assert (await ContractDocument.get(contract.id)).status == ContractStatus.UNDER_REVIEW

    # Decided once per version: the old approval can't be decided again,
    # a new assignment on v3 can.
    res = await reviewer_client.put(f"/contract/{contract.id}/approval/decide", json={"status": "approved"})
    assert res.status_code == 403
    res = await api.post(f"/contract/{contract.id}/approval/assign", json={"reviewer_id": reviewer["id"]})
    assert res.json()["version"] == body["version"]
    res = await reviewer_client.put(f"/contract/{contract.id}/approval/decide", json={"status": "approved"})
    assert res.status_code == 200


async def test_changes_requested_is_not_superseded(api, make_client):
    contract, reviewer, reviewer_client = await _setup(api, make_client)
    await api.post(f"/contract/{contract.id}/approval/assign", json={"reviewer_id": reviewer["id"]})
    await reviewer_client.put(f"/contract/{contract.id}/approval/decide", json={"status": "changes_requested"})
    assert (await _upload(api, contract.id))["approvals_superseded"] == 0


async def test_setting_blocks_approval_until_critical_findings_are_decided(api, make_client):
    contract, reviewer, reviewer_client = await _setup(api, make_client)
    analysis = ContractAnalysis(contract_id=str(contract.id), org_id=contract.org_id, version=contract.version, findings=[
        {"id": "f1", "severity": "critical", "fingerprint": "fp-crit"},
        {"id": "f2", "severity": "low", "fingerprint": "fp-low"},
    ])
    await analysis.insert()
    res = await api.patch("/settings/org", json={"require_decisions_on_critical": True})
    assert res.status_code == 200 and res.json()["require_decisions_on_critical"] is True
    assert (await reviewer_client.patch("/settings/org", json={"require_decisions_on_critical": False})).status_code == 403

    await api.post(f"/contract/{contract.id}/approval/assign", json={"reviewer_id": reviewer["id"]})
    res = await reviewer_client.put(f"/contract/{contract.id}/approval/decide", json={"status": "approved"})
    assert res.status_code == 409
    assert res.json()["error"]["extra_details"]["fingerprints"] == ["fp-crit"]
    # Requesting changes is never blocked.
    approval = await Approval.find_one(Approval.contract_id == str(contract.id))
    assert approval.status == ApprovalStatus.PENDING

    res = await api.put(f"/contract/{contract.id}/findings/fp-crit/decision",
                        json={"decision": "must_fix"})
    assert res.status_code == 200, res.text
    assert await FindingDecision.find_one(FindingDecision.fingerprint == "fp-crit")
    res = await reviewer_client.put(f"/contract/{contract.id}/approval/decide", json={"status": "approved"})
    assert res.status_code == 200


async def test_setting_off_does_not_block(api, make_client):
    contract, reviewer, reviewer_client = await _setup(api, make_client)
    await ContractAnalysis(contract_id=str(contract.id), org_id=contract.org_id, version=contract.version,
                           findings=[{"id": "f1", "severity": "critical", "fingerprint": "fp"}]).insert()
    await api.post(f"/contract/{contract.id}/approval/assign", json={"reviewer_id": reviewer["id"]})
    res = await reviewer_client.put(f"/contract/{contract.id}/approval/decide", json={"status": "approved"})
    assert res.status_code == 200


async def test_round_report_counts_match_the_stored_round(api, make_client):
    contract, _, reviewer_client = await _setup(api, make_client)
    assert (await reviewer_client.get(f"/contract/{contract.id}/rounds/latest")).json() is None
    round_ = ReviewRound(
        contract_id=str(contract.id), org_id=contract.org_id, from_version=1, to_version=3,
        findings=[{"fingerprint": "a", "status": "new"}, {"fingerprint": "b", "status": "resolved"},
                  {"fingerprint": "c", "status": "resolved"}, {"fingerprint": "d", "status": "regression"}],
        unrequested_changes=[{"clause_id": "4"}],
        requirement_results=[{"requirement_id": "r1", "status": "met"}, {"requirement_id": "r2", "status": "not_met"},
                             {"requirement_id": "r3", "status": "not_demonstrated"}],
        requirement_check={"status": "done"},
    )
    await round_.insert()

    res = await reviewer_client.get(f"/contract/{contract.id}/rounds/3")
    assert res.status_code == 200
    body = res.json()
    assert body["findings"]["counts"]["resolved"] == 2 and body["findings"]["counts"]["new"] == 1
    assert sum(body["findings"]["counts"].values()) == len(round_.findings)
    assert body["requirements"]["counts"] == {"met": 1, "partial": 0, "not_met": 1, "not_demonstrated": 1, "not_checked": 0}
    assert [f["fingerprint"] for f in body["new_risks"]] == ["a", "d"]
    assert body["unrequested_changes"] == [{"clause_id": "4"}]
    assert (await reviewer_client.get(f"/contract/{contract.id}/rounds/9")).status_code == 404
    latest = (await reviewer_client.get(f"/contract/{contract.id}/rounds/latest")).json()
    assert latest["to_version"] == 3 and latest["id"] == body["id"]

    outsider = make_client()
    await register(outsider)
    assert (await outsider.get(f"/contract/{contract.id}/rounds/3")).status_code in (403, 404)

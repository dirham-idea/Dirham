"""FR-REV-07 (#82): the rounds timeline lists one row per target version,
oldest first, with its upload and approval."""
from app.models.approval import Approval, ApprovalStatus
from app.models.contract_version import ContractVersion
from app.models.documentUploaded import ContractDocument
from app.models.organization import Membership, Organization, Role
from app.models.review_round import ReviewRound
from tests.conftest import register


async def test_timeline_rows_carry_upload_and_approval(api, make_client):
    owner = await register(api, name="Owner Name")
    org = Organization(name="Acme", created_by=owner["id"])
    await org.insert()
    await Membership(user_id=owner["id"], org_id=str(org.id), role=Role.ADMIN).insert()
    contract = ContractDocument(file_name="c.pdf", file_id="f", content="x", org_id=str(org.id), created_by=owner["id"])
    await contract.insert()
    cid = str(contract.id)

    await ContractVersion(contract_id=cid, version=3, content_hash="h", author_id=owner["id"], source="upload").insert()
    await ReviewRound(contract_id=cid, from_version=1, to_version=3,
                      findings=[{"fingerprint": "a", "status": "resolved"}],
                      requirement_results=[{"requirement_id": "r", "status": "not_met"}],
                      requirement_check={"status": "done"}, unrequested_changes=[{"kind": "modified"}]).insert()
    # A second check of v3 replaces the first in the timeline.
    newer = ReviewRound(contract_id=cid, from_version=1, to_version=3,
                        findings=[{"fingerprint": "a", "status": "resolved"}, {"fingerprint": "b", "status": "new"}])
    await newer.insert()
    await ReviewRound(contract_id=cid, from_version=3, to_version=5, status="failed", error="boom").insert()
    await Approval(contract_id=cid, reviewer_id=owner["id"], assigned_by=owner["id"], version=3,
                   status=ApprovalStatus.APPROVED).insert()

    res = await api.get(f"/contract/{cid}/rounds")
    assert res.status_code == 200
    rows = res.json()
    assert [r["to_version"] for r in rows] == [3, 5]
    assert rows[0]["id"] == str(newer.id) and rows[0]["counts"]["new"] == 1
    assert rows[0]["uploaded_by"] == "Owner Name" and rows[0]["uploaded_at"]
    assert rows[0]["approval_status"] == "approved"
    assert rows[1]["status"] == "failed" and rows[1]["approval_status"] is None

    outsider = make_client()
    await register(outsider)
    assert (await outsider.get(f"/contract/{cid}/rounds")).status_code in (403, 404)

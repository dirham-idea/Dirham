"""Optimistic concurrency (FR-COL-07), role gating (FR-COL-01) and stale-result
marking on contract edits (FR-COMP-06)."""
from app.models.documentUploaded import ContractDocument, StageStatus
from app.models.organization import Membership, Organization, Role
from tests.conftest import register


async def _org_with_contract(owner_id: str) -> ContractDocument:
    org = Organization(name="Acme", created_by=owner_id)
    await org.insert()
    await Membership(user_id=owner_id, org_id=str(org.id), role=Role.ADMIN).insert()
    contract = ContractDocument(file_name="nda.txt", file_id="f1", content="v1", org_id=str(org.id), created_by=owner_id)
    contract.extraction.status = StageStatus.DONE
    contract.compliance.status = StageStatus.DONE
    await contract.insert()
    return contract


async def test_save_with_current_version_bumps_version(api):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])
    res = await api.put(f"/contract/{contract.id}", json={"content": "v2", "expected_version": contract.version})
    assert res.status_code == 200, res.text
    assert res.json()["version"] == contract.version + 1


async def test_stale_version_is_rejected_with_409(api):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])
    first = await api.put(f"/contract/{contract.id}", json={"content": "v2", "expected_version": contract.version})
    assert first.status_code == 200
    stale = await api.put(f"/contract/{contract.id}", json={"content": "v3", "expected_version": contract.version})
    assert stale.status_code == 409
    details = stale.json()["error"]["extra_details"]
    assert details["current_version"] == contract.version + 1
    # #81: the real conflicting content, not just a version number — the
    # conflict-resolution dialog diffs against this instead of forcing a
    # bare reload that discards the caller's own unsaved draft.
    assert details["current_content"] == "v2"


async def test_viewer_cannot_edit(api, make_client):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])
    viewer_client = make_client()
    viewer = await register(viewer_client)
    await Membership(user_id=viewer["id"], org_id=contract.org_id, role=Role.VIEWER).insert()
    res = await viewer_client.put(f"/contract/{contract.id}", json={"content": "hacked"})
    assert res.status_code == 403


async def test_non_member_cannot_edit(api, make_client):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])
    outsider_client = make_client()
    await register(outsider_client)
    res = await outsider_client.put(f"/contract/{contract.id}", json={"content": "hacked"})
    assert res.status_code == 403


async def test_changed_content_marks_extraction_and_compliance_stale(api):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])
    res = await api.put(f"/contract/{contract.id}", json={"content": "v2", "expected_version": contract.version})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["extraction"]["status"] == "stale"
    assert body["compliance"]["status"] == "stale"


async def test_unchanged_content_does_not_mark_stale(api):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])
    res = await api.put(f"/contract/{contract.id}", json={"name": "renamed.txt", "expected_version": contract.version})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["extraction"]["status"] == "done"
    assert body["compliance"]["status"] == "done"

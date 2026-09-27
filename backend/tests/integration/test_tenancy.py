"""Cross-org access and org-less contracts (D-8, FR-PIPE-10)."""
from app.models.comment import Comment
from app.models.documentUploaded import ContractDocument
from app.models.job import JobType, ProcessingJob
from app.models.organization import Membership, Organization, Role
from tests.conftest import register


async def _org_with_contract(owner_id: str) -> ContractDocument:
    org = Organization(name="Acme", created_by=owner_id)
    await org.insert()
    await Membership(user_id=owner_id, org_id=str(org.id), role=Role.ADMIN).insert()
    contract = ContractDocument(file_name="nda.txt", file_id="f1", content="v1", org_id=str(org.id), created_by=owner_id)
    await contract.insert()
    return contract


async def test_creator_can_access_org_less_contract(api):
    owner = await register(api)
    contract = ContractDocument(file_name="draft.txt", file_id="f2", content="v1", created_by=owner["id"])
    await contract.insert()
    res = await api.put(f"/contract/{contract.id}", json={"content": "v2"})
    assert res.status_code == 200, res.text


async def test_non_creator_cannot_access_org_less_contract(api, make_client):
    owner = await register(api)
    contract = ContractDocument(file_name="draft.txt", file_id="f3", content="v1", created_by=owner["id"])
    await contract.insert()
    other_client = make_client()
    await register(other_client)
    res = await other_client.put(f"/contract/{contract.id}", json={"content": "hacked"})
    assert res.status_code == 403


async def test_list_contracts_scoped_to_caller_org(api, make_client):
    owner = await register(api)
    await _org_with_contract(owner["id"])

    outsider_client = make_client()
    await register(outsider_client)
    res = await outsider_client.get("/contract/")
    assert res.status_code == 200
    assert res.json() == []

    owner_res = await api.get("/contract/")
    assert owner_res.status_code == 200
    assert len(owner_res.json()) == 1


async def test_outsider_gets_403_on_contract_endpoints(api, make_client):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])

    outsider_client = make_client()
    await register(outsider_client)

    assert (await outsider_client.get(f"/contract/{contract.id}")).status_code == 403
    assert (await outsider_client.get(f"/contract/{contract.id}/file")).status_code == 403
    assert (await outsider_client.post(f"/contract/{contract.id}/extract-clauses")).status_code == 403
    assert (await outsider_client.post(f"/contract/{contract.id}/compliance-check")).status_code == 403
    assert (await outsider_client.post(f"/contract/{contract.id}/retry")).status_code == 403
    assert (await outsider_client.put(f"/contract/{contract.id}/status", json={"new_status": "approved"})).status_code == 403


async def test_viewer_can_read_but_not_run_pipeline(api, make_client):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])

    viewer_client = make_client()
    viewer = await register(viewer_client)
    await Membership(user_id=viewer["id"], org_id=contract.org_id, role=Role.VIEWER).insert()

    assert (await viewer_client.get(f"/contract/{contract.id}")).status_code == 200
    assert (await viewer_client.post(f"/contract/{contract.id}/extract-clauses")).status_code == 403


async def test_status_transitions_are_validated(api):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])

    # draft -> approved is not a valid direct transition
    res = await api.put(f"/contract/{contract.id}/status", json={"new_status": "approved"})
    assert res.status_code == 400

    res = await api.put(f"/contract/{contract.id}/status", json={"new_status": "under_review"})
    assert res.status_code == 200


async def test_editor_cannot_approve_only_admin_can(api, make_client):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])
    await api.put(f"/contract/{contract.id}/status", json={"new_status": "under_review"})

    editor_client = make_client()
    editor = await register(editor_client)
    await Membership(user_id=editor["id"], org_id=contract.org_id, role=Role.EDITOR).insert()

    res = await editor_client.put(f"/contract/{contract.id}/status", json={"new_status": "approved"})
    assert res.status_code == 403

    admin_res = await api.put(f"/contract/{contract.id}/status", json={"new_status": "approved"})
    assert admin_res.status_code == 200


async def test_job_endpoints_authorized_via_contract_org(api, make_client):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])
    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.EXTRACT_CLAUSES)
    await job.insert()

    outsider_client = make_client()
    await register(outsider_client)
    assert (await outsider_client.get(f"/jobs/{job.id}")).status_code == 403

    owner_res = await api.get(f"/jobs/{job.id}")
    assert owner_res.status_code == 200


async def test_presence_endpoints_authorized_via_contract_org(api, make_client):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])

    outsider_client = make_client()
    await register(outsider_client)
    res = await outsider_client.post(f"/contract/{contract.id}/presence/heartbeat")
    assert res.status_code == 403

    owner_res = await api.post(f"/contract/{contract.id}/presence/heartbeat")
    assert owner_res.status_code == 200


async def test_resolve_comment_requires_editor_on_contract(api, make_client):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])
    comment = Comment(contract_id=str(contract.id), author_id=owner["id"], text="fix this")
    await comment.insert()

    viewer_client = make_client()
    viewer = await register(viewer_client)
    await Membership(user_id=viewer["id"], org_id=contract.org_id, role=Role.VIEWER).insert()
    res = await viewer_client.put(f"/comments/{comment.id}/resolve")
    assert res.status_code == 403

    owner_res = await api.put(f"/comments/{comment.id}/resolve")
    assert owner_res.status_code == 200
    assert owner_res.json()["resolved"] is True

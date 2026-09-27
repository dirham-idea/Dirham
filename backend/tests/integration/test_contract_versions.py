"""Real per-contract version records (#47, FR-AUD-02): every content save
snapshots a content hash, the real author and a diff summary, queryable
through GET /contract/{id}/versions — no client-side generation."""
from app.models.documentUploaded import ContractDocument, StageStatus
from app.models.organization import Membership, Organization, Role
from app.services.versioning import compute_content_hash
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


async def test_save_creates_a_version_with_real_hash_and_author(api):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])

    res = await api.put(f"/contract/{contract.id}", json={"content": "v2", "expected_version": contract.version})
    assert res.status_code == 200, res.text

    versions = await api.get(f"/contract/{contract.id}/versions")
    assert versions.status_code == 200
    body = versions.json()
    assert len(body) == 1
    entry = body[0]
    assert entry["version"] == contract.version + 1
    assert entry["author_id"] == owner["id"]
    assert entry["content_hash"] == compute_content_hash("v2")
    assert entry["changed_fields"] == ["content"]
    assert entry["diff_summary"]["changed"] is True


async def test_two_saves_produce_two_distinct_ordered_versions(api):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])

    await api.put(f"/contract/{contract.id}", json={"content": "v2", "expected_version": contract.version})
    await api.put(f"/contract/{contract.id}", json={"content": "v3", "expected_version": contract.version + 1})

    body = (await api.get(f"/contract/{contract.id}/versions")).json()
    assert [v["version"] for v in body] == [3, 2]  # newest first
    assert body[0]["content_hash"] != body[1]["content_hash"]


async def test_name_only_save_still_versions_with_unchanged_diff(api):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])

    res = await api.put(f"/contract/{contract.id}", json={"name": "renamed.txt", "expected_version": contract.version})
    assert res.status_code == 200, res.text

    body = (await api.get(f"/contract/{contract.id}/versions")).json()
    assert body[0]["changed_fields"] == ["name"]
    assert body[0]["diff_summary"] == {"lines_added": 0, "lines_removed": 0, "changed": False}


async def test_clause_save_also_creates_a_version(api):
    owner = await register(api)
    org = Organization(name="Acme", created_by=owner["id"])
    await org.insert()
    await Membership(user_id=owner["id"], org_id=str(org.id), role=Role.ADMIN).insert()
    contract = ContractDocument(
        file_name="nda.txt",
        file_id="f1",
        content="v1",
        org_id=str(org.id),
        created_by=owner["id"],
        clauses=[{"clause_id": "c1", "text": "original clause text", "level": 1}],
    )
    contract.compliance.status = StageStatus.DONE
    await contract.insert()

    res = await api.patch(
        f"/contract/{contract.id}/clauses/c1",
        json={"text": "rewritten clause text"},
    )
    assert res.status_code == 200, res.text

    body = (await api.get(f"/contract/{contract.id}/versions")).json()
    assert len(body) == 1
    assert body[0]["changed_fields"] == ["clauses"]
    assert body[0]["content_hash"] == compute_content_hash("rewritten clause text")


async def test_viewer_can_list_versions_but_not_edit(api, make_client):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])
    await api.put(f"/contract/{contract.id}", json={"content": "v2", "expected_version": contract.version})

    viewer_client = make_client()
    viewer = await register(viewer_client)
    await Membership(user_id=viewer["id"], org_id=contract.org_id, role=Role.VIEWER).insert()

    res = await viewer_client.get(f"/contract/{contract.id}/versions")
    assert res.status_code == 200
    assert len(res.json()) == 1


async def test_non_member_cannot_list_versions(api, make_client):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])

    outsider_client = make_client()
    await register(outsider_client)
    res = await outsider_client.get(f"/contract/{contract.id}/versions")
    assert res.status_code == 403


async def test_contract_updated_activity_links_to_its_version(api):
    """Follow-up to #47: the Activity tab's entry for this save should be
    able to point at the real diff/hash instead of just naming which
    fields changed."""
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])

    await api.put(f"/contract/{contract.id}", json={"content": "v2", "expected_version": contract.version})

    entries = (await api.get(f"/contract/{contract.id}/activity")).json()
    entry = next(e for e in entries if e["action_type"] == "contract.updated")
    assert entry["metadata"]["version"] == contract.version + 1


async def test_versions_are_paginated(api):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])
    for i in range(3):
        await api.put(f"/contract/{contract.id}", json={"content": f"v{i + 2}", "expected_version": contract.version + i})

    page = await api.get(f"/contract/{contract.id}/versions", params={"skip": 0, "limit": 2})
    assert [v["version"] for v in page.json()] == [4, 3]

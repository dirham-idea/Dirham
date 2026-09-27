"""Clause save + regenerate (FR-AI-07): the actual bug this exists to fix —
regenerating a clause used to be a frontend stub that saved nothing."""
from app.models.documentUploaded import ContractDocument, StageStatus
from app.models.organization import Membership, Organization, Role
from app.services.clause_regeneration import ClauseRegenerationResult
from tests.conftest import register


async def _org_with_contract(owner_id: str) -> ContractDocument:
    org = Organization(name="Acme", created_by=owner_id)
    await org.insert()
    await Membership(user_id=owner_id, org_id=str(org.id), role=Role.ADMIN).insert()
    contract = ContractDocument(
        file_name="nda.txt",
        file_id="f1",
        content="v1",
        org_id=str(org.id),
        created_by=owner_id,
        clauses=[{"clause_id": "1", "text": "Liability is unlimited.", "heading": "Liability", "level": 1}],
        risks=[{"finding_id": "COMP-001", "affected_clauses": [{"clause_id": "1"}]}],
    )
    contract.compliance.status = StageStatus.DONE
    await contract.insert()
    return contract


# ---------- PATCH /contract/{id}/clauses/{clause_id} ----------


async def test_patch_clause_bumps_version_and_marks_compliance_stale(api):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])

    res = await api.patch(
        f"/contract/{contract.id}/clauses/1",
        json={"text": "Liability is capped at fees paid.", "expected_version": contract.version},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["version"] == contract.version + 1
    assert body["compliance"]["status"] == "stale"
    assert body["clauses"][0]["text"] == "Liability is capped at fees paid."


async def test_patch_clause_logs_activity(api):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])

    await api.patch(
        f"/contract/{contract.id}/clauses/1",
        json={"text": "New text.", "expected_version": contract.version},
    )

    activity = await api.get(f"/contract/{contract.id}/activity")
    assert activity.status_code == 200, activity.text
    entries = activity.json()
    action_types = [e["action_type"] for e in entries]
    assert "contract.clause_updated" in action_types
    # Links this entry to its ContractVersion snapshot (#47 follow-up) so
    # the Activity tab can point at the real diff/hash for this save.
    entry = next(e for e in entries if e["action_type"] == "contract.clause_updated")
    assert entry["metadata"]["version"] == contract.version + 1


async def test_patch_clause_stale_version_returns_409(api):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])

    first = await api.patch(
        f"/contract/{contract.id}/clauses/1",
        json={"text": "First edit.", "expected_version": contract.version},
    )
    assert first.status_code == 200

    stale = await api.patch(
        f"/contract/{contract.id}/clauses/1",
        json={"text": "Second edit, stale.", "expected_version": contract.version},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["extra_details"]["current_version"] == contract.version + 1


async def test_patch_unknown_clause_returns_404(api):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])

    res = await api.patch(
        f"/contract/{contract.id}/clauses/does-not-exist",
        json={"text": "New text."},
    )
    assert res.status_code == 404


async def test_patch_clause_viewer_forbidden(api, make_client):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])
    viewer_client = make_client()
    viewer = await register(viewer_client)
    await Membership(user_id=viewer["id"], org_id=contract.org_id, role=Role.VIEWER).insert()

    res = await viewer_client.patch(
        f"/contract/{contract.id}/clauses/1",
        json={"text": "hacked"},
    )
    assert res.status_code == 403


async def test_patch_clause_outsider_forbidden(api, make_client):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])
    outsider_client = make_client()
    await register(outsider_client)

    res = await outsider_client.patch(
        f"/contract/{contract.id}/clauses/1",
        json={"text": "hacked"},
    )
    assert res.status_code == 403


# ---------- POST /contract/{id}/clauses/{clause_id}/regenerate ----------


async def test_regenerate_returns_backend_proposal_without_saving(api, monkeypatch):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])

    stub_result = ClauseRegenerationResult(
        text="Liability is capped at fees paid in the prior 12 months.",
        rationale="Caps liability per policy.",
        addressed_finding_ids=["COMP-001"],
    )
    monkeypatch.setattr(api_contract_module(), "regenerate_clause", lambda contract, clause_id, policy_context=None: stub_result)

    res = await api.post(f"/contract/{contract.id}/clauses/1/regenerate")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["text"] == stub_result.text
    assert body["addressed_finding_ids"] == ["COMP-001"]

    # Nothing persisted — regenerate proposes, PATCH saves.
    unchanged = await ContractDocument.get(contract.id)
    assert unchanged.version == contract.version
    assert unchanged.clauses[0].text == "Liability is unlimited."


async def test_regenerate_unknown_clause_returns_404(api):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])

    res = await api.post(f"/contract/{contract.id}/clauses/does-not-exist/regenerate")
    assert res.status_code == 404


async def test_regenerate_llm_failure_maps_to_502(api, monkeypatch):
    from app.exceptions import LLMUnavailable

    owner = await register(api)
    contract = await _org_with_contract(owner["id"])

    def _raise(contract, clause_id, policy_context=None):
        raise LLMUnavailable("ollama is down")

    monkeypatch.setattr(api_contract_module(), "regenerate_clause", _raise)

    res = await api.post(f"/contract/{contract.id}/clauses/1/regenerate")
    assert res.status_code == 502


async def test_regenerate_viewer_forbidden(api, make_client):
    owner = await register(api)
    contract = await _org_with_contract(owner["id"])
    viewer_client = make_client()
    viewer = await register(viewer_client)
    await Membership(user_id=viewer["id"], org_id=contract.org_id, role=Role.VIEWER).insert()

    res = await viewer_client.post(f"/contract/{contract.id}/clauses/1/regenerate")
    assert res.status_code == 403


def api_contract_module():
    import app.api.contract as m
    return m

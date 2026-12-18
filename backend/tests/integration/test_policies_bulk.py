"""Bulk "Add policies" (FR-POL-05) and the field/country catalog."""
from app.models.policy import PoStatus, Template
from tests.conftest import register


def _policy(name: str = "GDPR baseline", country: str = "Germany", **extra) -> dict:
    return {
        "name": name,
        "country": country,
        "policy_type": "Data Protection",
        "clauses": [{"title": "Lawful basis", "text": "Process personal data only with a lawful basis."}],
        **extra,
    }


async def test_bulk_create_forces_draft_and_session_owner(api):
    user = await register(api)
    body = {"policies": [_policy(status="active", created_by="someone@else.com", source_url="https://gesetze.de/bdsg")]}
    res = await api.post("/templates/bulk", json=body)
    assert res.status_code == 200, res.text
    [created] = res.json()["created"]
    assert created["status"] == PoStatus.DRAFT
    assert created["created_by"] == user["email"]
    assert created["source_url"] == "https://gesetze.de/bdsg"
    stored = await Template.get(created["id"])
    assert stored.status == PoStatus.DRAFT and stored.created_by == user["email"]


async def test_bulk_create_skips_names_already_owned(api):
    await register(api)
    first = await api.post("/templates/bulk", json={"policies": [_policy()]})
    assert first.status_code == 200
    again = await api.post("/templates/bulk", json={"policies": [_policy(name=" gdpr BASELINE "), _policy(name="Retention")]})
    assert again.status_code == 200, again.text
    assert again.json()["skipped"] == [" gdpr BASELINE "]
    assert [p["name"] for p in again.json()["created"]] == ["Retention"]


async def test_same_name_owned_by_another_user_is_not_skipped(api, make_client):
    await register(api)
    await api.post("/templates/bulk", json={"policies": [_policy()]})
    other = make_client()
    await register(other)
    res = await other.post("/templates/bulk", json={"policies": [_policy()]})
    assert res.status_code == 200
    assert len(res.json()["created"]) == 1


async def test_bulk_create_rejects_empty_and_oversized_batches(api):
    await register(api)
    assert (await api.post("/templates/bulk", json={"policies": []})).status_code == 422
    too_many = {"policies": [_policy(name=f"P{i}") for i in range(21)]}
    assert (await api.post("/templates/bulk", json=too_many)).status_code == 422


async def test_bulk_create_requires_auth(api):
    res = await api.post("/templates/bulk", json={"policies": [_policy()]})
    assert res.status_code == 401


async def test_catalog_merges_fixed_lists_with_used_values(api):
    user = await register(api)
    await Template(name="X", country="Atlantis", policy_type="Space Law", created_by=user["email"]).insert()
    res = await api.get("/templates/catalog")
    assert res.status_code == 200
    body = res.json()
    assert {"Germany", "Qatar", "Atlantis"} <= set(body["countries"])
    assert {"Data Protection", "Space Law"} <= set(body["policy_types"])
    assert body["countries"] == sorted(body["countries"])


async def test_update_and_delete_keep_the_policy_index_in_sync(api, monkeypatch):
    """FR-POL-02: saving a policy re-embeds it (it used to skip updates), and
    deleting it removes its points. An embedder outage never fails the save."""
    from app.exceptions import LLMUnavailable
    from app.services.embedding import TextDocumentProcessor

    embedded, deleted = [], []

    async def fake_embed(template):
        embedded.append((str(template.id), template.version, template.name))
        if template.name == "Down":
            raise LLMUnavailable("brev down")

    async def fake_delete(template_id):
        deleted.append(template_id)

    monkeypatch.setattr(TextDocumentProcessor, "embed_template", fake_embed)
    monkeypatch.setattr(TextDocumentProcessor, "delete_template", fake_delete)

    await register(api)
    created = (await api.post("/templates/bulk", json={"policies": [_policy()]})).json()["created"][0]
    res = await api.patch(f"/templates/{created['id']}", json={"name": "Renamed"})
    assert res.status_code == 200, res.text
    assert embedded[-1] == (created["id"], created["version"] + 1, "Renamed")

    down = await api.patch(f"/templates/{created['id']}", json={"name": "Down"})
    assert down.status_code == 200, down.text

    assert (await api.delete(f"/templates/{created['id']}")).status_code == 200
    assert deleted == [created["id"]]

"""DEMO DATA from the Settings page: POST/DELETE /demo/seed run the same
seed and removal as `make seed-demo` / `make unseed-demo`, scoped to the
caller, on by default (production included) and refused when the server
turns demo data off."""
from app.config import settings
from app.models.documentUploaded import ContractDocument
from app.models.organization import Organization
from app.models.project import Project
from tests.conftest import register


async def test_load_then_remove_demo_data(api, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_SEED_ENABLED", True)
    await register(api)

    before = (await api.get("/demo/seed")).json()
    assert before == {"enabled": True, "seeded": False, "projects": []}

    loaded = await api.post("/demo/seed")
    assert loaded.status_code == 200, loaded.text
    body = loaded.json()
    assert body["seeded"] is True
    assert "OPGI-2026-14" in {p["reference"] for p in body["projects"]}
    assert await ContractDocument.find(ContractDocument.demo_seed == True).count() > 0  # noqa: E712

    # The caller sees the demo chantiers through the demo org.
    listed = {p["reference"] for p in (await api.get("/projects/")).json()}
    assert "OPGI-2026-14" in listed

    removed = await api.delete("/demo/seed")
    assert removed.status_code == 200
    assert removed.json()["seeded"] is False
    assert await ContractDocument.find(ContractDocument.demo_seed == True).count() == 0  # noqa: E712
    assert await Project.find(Project.demo_seed == True).count() == 0  # noqa: E712
    assert await Organization.find(Organization.created_by == "seed-demo").count() == 0


async def test_reseeding_replaces_instead_of_duplicating(api, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_SEED_ENABLED", True)
    await register(api)
    await api.post("/demo/seed")
    first = await ContractDocument.find(ContractDocument.demo_seed == True).count()  # noqa: E712
    await api.post("/demo/seed")
    assert await ContractDocument.find(ContractDocument.demo_seed == True).count() == first  # noqa: E712


async def test_on_by_default_in_production(api, monkeypatch):
    monkeypatch.setattr(settings, "ENV", "production")
    await register(api)
    assert (await api.get("/demo/seed")).json()["enabled"] is True
    assert (await api.post("/demo/seed")).status_code == 200


async def test_each_user_loads_and_removes_only_their_own_demo(make_client, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_SEED_ENABLED", True)
    alice, bob = make_client(), make_client()
    await register(alice)
    await register(bob)

    await alice.post("/demo/seed")
    per_user = await ContractDocument.find(ContractDocument.demo_seed == True).count()  # noqa: E712
    # Bob loading (and reloading) his demo leaves Alice's in place.
    await bob.post("/demo/seed")
    await bob.post("/demo/seed")
    assert await ContractDocument.find(ContractDocument.demo_seed == True).count() == 2 * per_user  # noqa: E712
    assert (await alice.get("/demo/seed")).json()["seeded"] is True

    # Each sees only their own demo org's chantiers.
    bob_projects = (await bob.get("/demo/seed")).json()["projects"]
    alice_projects = (await alice.get("/demo/seed")).json()["projects"]
    assert {p["id"] for p in bob_projects}.isdisjoint({p["id"] for p in alice_projects})

    removed = await bob.delete("/demo/seed")
    assert removed.json()["seeded"] is False
    assert (await alice.get("/demo/seed")).json()["seeded"] is True
    assert await ContractDocument.find(ContractDocument.demo_seed == True).count() == per_user  # noqa: E712
    assert await Organization.find(Organization.created_by == "seed-demo").count() == 1


async def test_refused_when_demo_data_is_off(api, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_SEED_ENABLED", False)
    await register(api)

    assert (await api.get("/demo/seed")).json()["enabled"] is False
    assert (await api.post("/demo/seed")).status_code == 403
    assert (await api.delete("/demo/seed")).status_code == 403
    assert await Project.find(Project.demo_seed == True).count() == 0  # noqa: E712

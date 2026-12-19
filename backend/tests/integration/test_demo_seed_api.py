"""DEMO DATA from the dashboard: POST/DELETE /demo/seed run the same seed
and removal as `make seed-demo` / `make unseed-demo`, and are refused when
the server turns demo data off."""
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


async def test_refused_when_demo_data_is_off(api, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_SEED_ENABLED", None)
    monkeypatch.setattr(settings, "ENV", "production")
    await register(api)

    assert (await api.get("/demo/seed")).json()["enabled"] is False
    assert (await api.post("/demo/seed")).status_code == 403
    assert (await api.delete("/demo/seed")).status_code == 403
    assert await Project.find(Project.demo_seed == True).count() == 0  # noqa: E712

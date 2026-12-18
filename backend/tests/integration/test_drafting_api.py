"""#30: drafting a contract from a law template. The job publisher is stubbed."""
import pytest

from app.api import drafting as drafting_api
from app.models.documentUploaded import ContractDocument
from app.models.job import JobType, ProcessingJob
from tests.conftest import register

VALUES = {
    "salarie": "Karim Benali", "salarie_naissance": "1990-03-02", "salarie_adresse": "Cité 300 logements, Blida",
    "date_debut": "2027-01-04", "date_fin": "2027-06-30",
}


@pytest.fixture
def published(monkeypatch):
    sent = []

    async def fake_publish(job_type, job_id, contract_id):
        sent.append((job_type, contract_id))

    monkeypatch.setattr(drafting_api, "publish_job", fake_publish)
    return sent


async def test_templates_are_listed_with_their_articles(api):
    await register(api)
    res = await api.get("/drafting/templates")
    assert res.status_code == 200, res.text
    cdd = next(t for t in res.json() if t["template_id"] == "cdd-chantier")
    assert any(e["article_id"] == "DZ-LOI-90-11-art-12" for e in cdd["elements"])


async def test_preview_turns_the_checklist_green_as_fields_are_filled(api):
    await register(api)
    empty = (await api.post("/drafting/templates/cdd-chantier/preview", json={"values": {}})).json()
    assert not all(i["done"] for i in empty["checklist"])
    assert empty["errors"] == []  # empty required fields are not errors while typing
    full = (await api.post("/drafting/templates/cdd-chantier/preview", json={"values": VALUES})).json()
    assert all(i["done"] for i in full["checklist"])


async def test_preview_refuses_a_trial_period_the_law_forbids(api):
    await register(api)
    res = await api.post("/drafting/templates/cdd-chantier/preview", json={"values": {**VALUES, "essai_mois": 12}})
    [err] = res.json()["errors"]
    assert err["key"] == "essai_mois" and err["article_id"] == "DZ-LOI-90-11-art-18"


async def test_drafting_creates_a_split_draft_and_queues_its_check(api, published):
    user = await register(api)
    res = await api.post("/drafting/templates/cdd-chantier/contracts", json={"values": VALUES})
    assert res.status_code == 201, res.text
    contract = await ContractDocument.get(res.json()["contract_id"])
    assert contract.status == "draft" and contract.source == "drafted"
    assert contract.created_by == user["id"] and contract.org_id
    assert contract.template["template_id"] == "cdd-chantier"
    assert contract.extraction.status == "done" and contract.extraction_coverage == 1.0
    motif = next(c for c in contract.clauses if c.elements == ["motif"])
    assert "OPGI-2026-14" in motif.text
    assert motif.articles[0]["article_id"] == "DZ-LOI-90-11-art-12"
    job = await ProcessingJob.get(res.json()["job_id"])
    assert job.job_type == JobType.COMPLIANCE_CHECK
    assert published == [(JobType.COMPLIANCE_CHECK.value, str(contract.id))]


async def test_drafting_with_form_errors_creates_nothing(api, published):
    await register(api)
    res = await api.post("/drafting/templates/cdd-chantier/contracts", json={"values": {**VALUES, "essai_mois": 12}})
    assert res.status_code == 422
    assert res.json()["error"]["extra_details"]["errors"][0]["key"] == "essai_mois"
    assert await ContractDocument.count() == 0 and published == []


async def test_drafting_into_an_org_the_user_is_not_in_is_forbidden(api, published):
    await register(api)
    res = await api.post("/drafting/templates/cdd-chantier/contracts",
                         json={"values": VALUES, "org_id": "64b7f0f0f0f0f0f0f0f0f0f0"})
    assert res.status_code == 403

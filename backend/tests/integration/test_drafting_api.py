"""#30: drafting a contract from a law template. The job publisher is stubbed."""
import pytest

from app.api import drafting as drafting_api
from app.models.documentUploaded import ContractDocument
from app.models.job import JobType, ProcessingJob
from tests.conftest import register

VALUES = {
    "salarie": "Karim Benali", "salarie_naissance": "1990-03-02", "salarie_adresse": "Cité 300 logements, Blida",
    "motif": "pour l'exécution des travaux du lot 3 du marché OPGI-2026-14, contrat de travaux non renouvelable",
    "date_debut": "2027-01-04", "date_fin": "2027-06-30",
}


@pytest.fixture
def published(monkeypatch):
    sent = []

    async def fake_publish(job_type, job_id, contract_id):
        sent.append((job_type, contract_id))

    monkeypatch.setattr(drafting_api, "publish_job", fake_publish)
    return sent


async def test_templates_are_listed_with_their_articles_and_examples(api):
    await register(api)
    res = await api.get("/drafting/templates")
    assert res.status_code == 200, res.text
    cdd = next(t for t in res.json() if t["template_id"] == "cdd-chantier")
    assert any(e["article_id"] == "DZ-LOI-90-11-art-12" for e in cdd["elements"])
    motif = next(f for f in cdd["fields"] if f["key"] == "motif")
    assert motif["articles"][0]["article_id"] == "DZ-LOI-90-11-art-12"
    assert "durée déterminée" in cdd["articles"]["DZ-LOI-90-11-art-12"]["text"]
    assert {e["id"] for e in cdd["examples"]} == {"conforme", "a_risques"}


async def test_preview_turns_the_checklist_green_as_fields_are_filled(api):
    await register(api)
    empty = (await api.post("/drafting/templates/cdd-chantier/preview", json={"values": {}})).json()
    assert {i["status"] for i in empty["checklist"]["items"]} == {"pending"}
    assert empty["errors"] == []  # empty required fields are not errors while typing
    full = (await api.post("/drafting/templates/cdd-chantier/preview", json={"values": VALUES})).json()
    assert {i["status"] for i in full["checklist"]["items"]} == {"present"}
    assert full["findings"] == [] and full["complete"]


async def test_preview_flags_a_trial_period_the_law_forbids_on_its_field(api):
    await register(api)
    res = await api.post("/drafting/templates/cdd-chantier/preview", json={"values": {**VALUES, "essai_mois": 12}})
    body = res.json()
    assert body["errors"] == []
    [w] = body["warnings"]
    assert w["key"] == "essai_mois" and w["article_id"] == "DZ-LOI-90-11-art-18"


async def test_drafting_creates_a_contract_already_checked_by_its_template(api, published):
    user = await register(api)
    res = await api.post("/drafting/templates/cdd-chantier/contracts",
                         json={"values": {**VALUES, "essai_mois": 12, "date_fin": ""}})
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["job_id"] is None and published == []  # no AI review unless asked
    contract = await ContractDocument.get(body["contract_id"])
    assert contract.status == "under_review" and contract.source == "drafted"
    assert contract.created_by == user["id"] and contract.org_id
    assert contract.template["template_id"] == "cdd-chantier"
    assert contract.extraction.status == "done" and contract.extraction_coverage == 1.0
    assert contract.compliance.status == "done"
    assert {r["finding_id"] for r in contract.risks} == {"CHK-cdd-chantier-duree", "LIM-cdd-chantier-essai_mois"}
    assert contract.compliance_score == body["compliance_score"] < 1
    assert contract.law_check["template_checklist"]["present"] == 1
    motif = next(c for c in contract.clauses if c.elements == ["motif"])
    assert "OPGI-2026-14" in motif.text
    assert motif.articles[0]["article_id"] == "DZ-LOI-90-11-art-12"


async def test_drafting_can_queue_the_ai_review_on_top(api, published):
    await register(api)
    res = await api.post("/drafting/templates/cdd-chantier/contracts", json={"values": VALUES, "ai_review": True})
    assert res.status_code == 201, res.text
    contract = await ContractDocument.get(res.json()["contract_id"])
    job = await ProcessingJob.get(res.json()["job_id"])
    assert job.job_type == JobType.COMPLIANCE_CHECK
    assert published == [(JobType.COMPLIANCE_CHECK.value, str(contract.id))]
    assert contract.compliance_score == 1.0 and contract.compliance.status == "running"


async def test_drafting_with_form_errors_creates_nothing(api, published):
    await register(api)
    res = await api.post("/drafting/templates/cdd-chantier/contracts", json={"values": {**VALUES, "salarie": ""}})
    assert res.status_code == 422
    assert res.json()["error"]["extra_details"]["errors"][0]["key"] == "salarie"
    assert await ContractDocument.count() == 0 and published == []


async def test_drafting_into_an_org_the_user_is_not_in_is_forbidden(api, published):
    await register(api)
    res = await api.post("/drafting/templates/cdd-chantier/contracts",
                         json={"values": VALUES, "org_id": "64b7f0f0f0f0f0f0f0f0f0f0"})
    assert res.status_code == 403


async def test_regenerating_a_drafted_clause_uses_the_template_not_a_model(api, published, monkeypatch):
    from app.api import contract as contract_api

    def no_model(*a, **k):
        raise AssertionError("the model must not be called")

    monkeypatch.setattr(contract_api, "regenerate_clause", no_model)
    await register(api)
    res = await api.post("/drafting/templates/cdd-chantier/contracts",
                         json={"values": {**VALUES, "motif": "pour les besoins du service"}})
    contract = await ContractDocument.get(res.json()["contract_id"])
    [finding] = contract.risks
    clause_id = finding["affected_clauses"][0]["clause_id"]
    fix = await api.post(f"/contract/{contract.id}/clauses/{clause_id}/regenerate")
    assert fix.status_code == 200, fix.text
    body = fix.json()
    assert body["addressed_finding_ids"] == ["CHK-cdd-chantier-motif"]
    assert "besoins du service" not in body["text"] and "lot 3" in body["text"]

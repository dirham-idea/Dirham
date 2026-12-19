"""Batch creation from CSV/CRM rows, and the lawyer hand-off."""
from app.models.activity import ActivityLog
from app.models.documentUploaded import ContractDocument
from app.models.lawyer_handoff import LawyerHandoff
from tests.conftest import register

GOOD = {"salarie": "Yacine Khelifi", "salarie_naissance": "12/05/1994", "salarie_adresse": "Boufarik",
        "motif": "pour l'exécution des travaux du lot 3 du marché OPGI-2026-14, contrat de travaux non renouvelable",
        "date_debut": "04/01/2027", "date_fin": "30/06/2027"}
VAGUE = GOOD | {"salarie": "Karim Benali", "motif": "pour les besoins du service", "date_fin": ""}
BROKEN = GOOD | {"salarie": "", "salarie_naissance": "pas une date"}


async def test_batch_dry_run_previews_every_row_and_writes_nothing(api):
    await register(api)
    res = await api.post("/drafting/templates/cdd-chantier/batch", json={"rows": [GOOD, VAGUE, BROKEN]})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["summary"] == {"total": 3, "ok": 1, "flagged": 1, "invalid": 1}
    good, vague, broken = body["results"]
    assert good["status"] == "ok" and good["score"] == 1.0 and good["values"]["date_debut"] == "2027-01-04"
    assert vague["status"] == "flagged" and vague["score"] < 1
    assert any(f["article_id"] == "DZ-LOI-90-11-art-12" for f in vague["findings"])
    assert {e["key"] for e in broken["errors"]} >= {"salarie", "salarie_naissance"}
    assert await ContractDocument.count() == 0


async def test_batch_creates_one_checked_contract_per_valid_row(api):
    await register(api)
    res = await api.post("/drafting/templates/cdd-chantier/batch",
                         json={"rows": [GOOD, VAGUE, BROKEN], "dry_run": False,
                               "source": {"kind": "csv", "label": "salaries.csv"}})
    assert res.status_code == 200, res.text
    body = res.json()
    created = [r for r in body["results"] if r.get("contract_id")]
    assert len(created) == 2 and "contract_id" not in body["results"][2]
    contracts = await ContractDocument.find_all().to_list()
    assert {c.template["batch"]["batch_id"] for c in contracts} == {body["batch_id"]}
    assert {c.template["batch"]["row"] for c in contracts} == {1, 2}
    vague = next(c for c in contracts if "Karim" in c.file_name)
    assert vague.risks and vague.compliance_score < 1
    assert await ActivityLog.find({"action_type": "contract.batch_created"}).count() == 1


async def test_batch_rejects_a_project_of_another_org(api):
    await register(api)
    res = await api.post("/drafting/templates/cdd-chantier/batch",
                         json={"rows": [GOOD], "dry_run": False, "project_id": "64b7f0f0f0f0f0f0f0f0f0f0"})
    assert res.status_code == 404


async def test_crm_sample_lists_map_to_template_values(api):
    await register(api)
    sources = (await api.get("/drafting/crm/sources")).json()
    hubspot = next(s for s in sources if s["provider"] == "hubspot")
    assert hubspot["kind"] == "crm" and hubspot["sample"] and not hubspot["connected"]
    lst = next(li for li in hubspot["lists"] if li["template_id"] == "cdd-chantier")
    body = (await api.get(f"/drafting/crm/hubspot/lists/{lst['id']}")).json()
    assert len(body["records"]) == lst["count"] and body["provider_label"] == "HubSpot"
    first = body["records"][0]["values"]
    assert first["salarie"] and first["poste"] and first["date_debut"]
    preview = await api.post("/drafting/templates/cdd-chantier/batch",
                             json={"rows": [r["values"] for r in body["records"]]})
    assert preview.json()["summary"]["invalid"] == 0


async def test_every_crm_and_recruitment_sample_gives_valid_rows_with_a_planted_gap(api):
    await register(api)
    sources = (await api.get("/drafting/crm/sources")).json()
    assert {s["kind"] for s in sources} == {"crm", "ats"} and len(sources) == 10
    for src in sources:
        for li in src["lists"]:
            body = (await api.get(f"/drafting/crm/{src['provider']}/lists/{li['id']}")).json()
            res = await api.post(f"/drafting/templates/{li['template_id']}/batch",
                                 json={"rows": [r["values"] for r in body["records"]]})
            summary = res.json()["summary"]
            # Each demo list maps cleanly, and keeps at least one gap the rules catch.
            assert summary["invalid"] == 0, (src["provider"], res.json()["results"])
            assert summary["flagged"] >= 1, src["provider"]


async def _drafted_contract(api):
    values = VAGUE | {"salarie_naissance": "1990-03-02", "date_debut": "2027-01-04"}
    res = await api.post("/drafting/templates/cdd-chantier/contracts", json={"values": values})
    assert res.status_code == 201, res.text
    return await ContractDocument.get(res.json()["contract_id"])


async def test_partners_are_ranked_by_the_contract_domain(api):
    await register(api)
    labor = (await api.get("/handoffs/partners", params={"category": "Employment"})).json()
    assert labor[0]["match"] and "labor" in labor[0]["domains"]


async def test_handoff_snapshots_findings_and_carries_the_opinion_back(api):
    await register(api)
    contract = await _drafted_contract(api)
    fids = [r["finding_id"] for r in contract.risks]
    res = await api.post(f"/contract/{contract.id}/handoffs",
                         json={"partner_id": "hadj-ali", "finding_ids": fids, "note": "Avant signature lundi"})
    assert res.status_code == 201, res.text
    h = res.json()
    assert h["status"] == "sent" and h["reference"].startswith("AV-")
    assert {f["finding_id"] for f in h["findings"]} == set(fids)
    assert h["partner"]["name"].startswith("Me ") and h["score_at_handoff"] == contract.compliance_score

    # One open hand-off per contract.
    again = await api.post(f"/contract/{contract.id}/handoffs", json={"partner_id": "ouali"})
    assert again.status_code == 409

    assert (await api.post(f"/handoffs/{h['id']}/review")).json()["status"] == "in_review"
    done = (await api.post(f"/handoffs/{h['id']}/opinion",
                           json={"verdict": "changes_requested", "note": "Préciser le motif (art. 12)."})).json()
    assert done["status"] == "changes_requested" and done["opinion"].startswith("Préciser")
    assert [e["status"] for e in done["events"]] == ["sent", "in_review", "changes_requested"]
    assert (await api.post(f"/handoffs/{h['id']}/cancel")).status_code == 409  # closed

    listed = (await api.get(f"/contract/{contract.id}/handoffs")).json()
    assert [x["id"] for x in listed] == [h["id"]]
    assert [x["id"] for x in (await api.get("/handoffs")).json()] == [h["id"]]
    refreshed = await ContractDocument.get(contract.id)
    assert refreshed.status == contract.status  # business status untouched


async def test_handoff_rejects_unknown_findings_and_outsiders(api, make_client):
    await register(api)
    contract = await _drafted_contract(api)
    bad = await api.post(f"/contract/{contract.id}/handoffs", json={"partner_id": "hadj-ali", "finding_ids": ["nope"]})
    assert bad.status_code == 422
    assert await LawyerHandoff.count() == 0
    async with make_client() as other:
        await register(other)
        res = await other.post(f"/contract/{contract.id}/handoffs", json={"partner_id": "hadj-ali"})
        assert res.status_code == 403

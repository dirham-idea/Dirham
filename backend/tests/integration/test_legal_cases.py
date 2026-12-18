"""Dirham Lawyer API: org scoping, the intake job (agent stubbed), and
opening a case into a chantier with its pre-filled documents."""
from beanie import PydanticObjectId

from app.models.documentUploaded import ContractDocument
from app.models.job import JobStatus, ProcessingJob
from app.models.legal_case import LegalCase
from app.models.project import Project
from app.services import jobs, legal_cases
from app.services.legal_cases import IntakeItem, IntakeReading
from tests.conftest import register

NOTE = "Karim Benali, licencié le 2026-03-03 par SARL Batimed, demande sa réintégration."


async def _no_queue(*args, **kwargs):
    return None


async def test_case_flow_from_notes_to_chantier(api, make_client, monkeypatch):
    monkeypatch.setattr("app.api.legal_cases.publish_job", _no_queue)
    await register(api, name="Amel Haddad")

    res = await api.post("/legal-cases", json={"client_name": "Karim Benali", "intake_text": NOTE})
    assert res.status_code == 201, res.text
    case_id = res.json()["id"]

    job_id = (await api.post(f"/legal-cases/{case_id}/analyze")).json()["job_id"]
    assert (await api.get(f"/legal-cases/{case_id}")).json()["analysis"]["status"] == "running"

    monkeypatch.setattr(legal_cases, "read_intake", lambda text: IntakeReading(case_type="labor", items=[
        IntakeItem(kind="party", field="opponent_name", quote="SARL Batimed", value="SARL Batimed"),
        IntakeItem(kind="date", field="dismissal_date", quote="2026-03-03", value="2026-03-03"),
        IntakeItem(kind="claim", field="client_request", quote="sa réintégration", value="ordonner sa réintégration"),
        IntakeItem(kind="fact", quote="never said", value="x"),
    ]))
    await jobs.run_analyze_intake_job(job_id)

    body = (await api.get(f"/legal-cases/{case_id}")).json()
    assert body["analysis"]["status"] == "done" and body["analysis"]["dropped"] == 1
    assert body["case_type"] == "labor"
    assert [NOTE[h["start"]:h["end"]] for h in body["highlights"]] == ["2026-03-03", "SARL Batimed", "sa réintégration"]
    assert body["missing_required"] == ["facts_summary"]

    res = await api.post(f"/legal-cases/{case_id}/open")
    assert res.status_code in (400, 422), res.text
    assert res.json()["error"]["extra_details"]["missing"] == ["facts_summary"]

    await api.patch(f"/legal-cases/{case_id}", json={"fields": {**body["fields"], "facts_summary": "Licenciement verbal."}})
    preview = (await api.get(f"/legal-cases/{case_id}/preview")).json()
    assert [d["template_id"] for d in preview["documents"]] == [
        "fiche-entretien", "convention-honoraires", "mandat", "saisine-inspection", "requete-sociale"]
    assert preview["to_ask"][0]["question"] and all(not a["required"] for a in preview["to_ask"])

    res = await api.post(f"/legal-cases/{case_id}/open")
    assert res.status_code == 201, res.text
    project = await Project.get(PydanticObjectId(res.json()["project_id"]))
    assert project.client == "Karim Benali" and project.name == "Karim Benali c/ SARL Batimed"
    docs = await ContractDocument.find(ContractDocument.project_id == str(project.id)).to_list()
    assert len(docs) == 5 and all(d.org_id == project.org_id and d.project_role == "case_document" for d in docs)
    dash = (await api.get(f"/projects/{project.id}")).json()
    assert dash["tree"]["case_document"] == 5
    mandat = next(d for d in docs if d.template["template_id"] == "mandat")
    assert "Maître Amel Haddad" in mandat.content and "Karim Benali" in mandat.content
    assert (await api.post(f"/legal-cases/{case_id}/open")).status_code == 409
    assert (await api.patch(f"/legal-cases/{case_id}", json={"client_name": "X"})).status_code == 409

    outsider = make_client()
    await register(outsider)
    assert (await outsider.get(f"/legal-cases/{case_id}")).status_code == 404
    assert (await outsider.get("/legal-cases")).json() == []


async def test_failed_reading_is_a_failure_not_an_empty_case(api, monkeypatch):
    monkeypatch.setattr("app.api.legal_cases.publish_job", _no_queue)
    await register(api)
    case_id = (await api.post("/legal-cases", json={"client_name": "K", "intake_text": NOTE})).json()["id"]
    job_id = (await api.post(f"/legal-cases/{case_id}/analyze")).json()["job_id"]

    def _down(text):
        from app.exceptions import LLMUnavailable
        raise LLMUnavailable("model down")

    monkeypatch.setattr(legal_cases, "read_intake", _down)
    await jobs.run_analyze_intake_job(job_id)
    case = await LegalCase.get(PydanticObjectId(case_id))
    assert case.analysis.status == "failed" and case.highlights == []
    assert (await ProcessingJob.get(PydanticObjectId(job_id))).status == JobStatus.FAILED


async def test_editing_the_notes_clears_stale_highlights(api, monkeypatch):
    monkeypatch.setattr("app.api.legal_cases.publish_job", _no_queue)
    await register(api)
    case_id = (await api.post("/legal-cases", json={"client_name": "K", "intake_text": NOTE})).json()["id"]
    res = await api.patch(f"/legal-cases/{case_id}", json={"highlights": [{"start": 0, "end": 5, "kind": "party"}]})
    assert res.json()["highlights"][0]["end"] == 5
    assert (await api.patch(f"/legal-cases/{case_id}", json={"highlights": [{"start": 0, "end": 999, "kind": "party"}]})).status_code in (400, 422)
    res = await api.patch(f"/legal-cases/{case_id}", json={"intake_text": NOTE + " Suite."})
    assert res.json()["highlights"] == [] and res.json()["analysis"]["status"] == "none"
    assert (await api.get("/legal-cases/catalog")).json()["case_types"][0]["slug"] == "civil"


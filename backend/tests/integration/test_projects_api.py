"""L2 portfolio API: org scoping, the computed dashboard, the claim letter,
and a clause fix lowering the flagged-CDD count."""
from datetime import datetime, timedelta

from app.models.documentUploaded import ContractDocument
from app.models.organization import Membership, Organization, Role
from app.models.project import Obligation, ObligationKind, Project
from tests.conftest import register

FINDING = {
    "finding_id": "f1", "severity": "high", "title": "Motif du CDD trop vague",
    "affected_clauses": [{"clause_id": "c2"}],
}


async def _project(owner_id: str) -> tuple[Project, ContractDocument]:
    org = Organization(name="Batimed", created_by=owner_id)
    await org.insert()
    await Membership(user_id=owner_id, org_id=str(org.id), role=Role.ADMIN).insert()
    now = datetime.utcnow()
    project = Project(
        org_id=str(org.id), reference="OPGI-2026-14", name="300 logements", client="OPGI",
        contract_amount=1_000_000, late_interest_rate=0.10, cdd_requalification_cost=500,
        obligations=[
            Obligation(obligation_id="sit-4", kind=ObligationKind.PAYMENT, label="Situation n°4",
                       due_date=now - timedelta(days=30), amount=100_000),
            Obligation(obligation_id="av-1", kind=ObligationKind.AVENANT, label="Avenant n°1",
                       due_date=now - timedelta(days=60), amount=170_000),
        ],
    )
    await project.insert()
    cdd = ContractDocument(
        file_name="CDD — Karim", file_id="x", org_id=str(org.id), created_by=owner_id,
        project_id=str(project.id), project_role="cdd", risks=[dict(FINDING)],
        clauses=[{"clause_id": "c2", "text": "Pour les besoins du service.", "level": 1}],
    )
    await cdd.insert()
    return project, cdd


async def test_dashboard_is_computed_and_scoped(api, make_client):
    owner = await register(api)
    project, cdd = await _project(owner["id"])

    res = await api.get(f"/projects/{project.id}")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["cdds"]["flagged"] == 1 and body["cdds"]["flagged_ids"] == [str(cdd.id)]
    assert round(body["avenants"]["share"], 2) == 0.17
    assert body["unpaid"]["total"] == 100_000
    assert body["at_stake"]["total"] == body["unpaid"]["total"] + body["unpaid"]["interest"] + 500
    assert body["tree"]["cdd"] == 1

    assert [p["id"] for p in (await api.get("/projects/")).json()] == [str(project.id)]

    outsider = make_client()
    await register(outsider)
    assert (await outsider.get(f"/projects/{project.id}")).status_code == 404
    assert (await outsider.get("/projects/")).json() == []


async def test_claim_letter_uses_the_computed_figures(api):
    owner = await register(api)
    project, _ = await _project(owner["id"])
    res = await api.post(f"/projects/{project.id}/obligations/sit-4/claim-letter")
    assert res.status_code == 200, res.text
    text = res.json()["text"]
    assert "Situation n°4" in text and "100 000 DA" in text and "30 jours" in text
    assert (await api.post(f"/projects/{project.id}/obligations/av-1/claim-letter")).status_code == 404


async def test_fixing_the_clause_unflags_the_cdd(api):
    owner = await register(api)
    project, cdd = await _project(owner["id"])

    res = await api.patch(f"/contract/{cdd.id}/clauses/c2", json={"text": "Pour les travaux du lot 3, jusqu'au 30/06."})
    assert res.status_code == 200, res.text

    body = (await api.get(f"/projects/{project.id}")).json()
    assert body["cdds"]["flagged"] == 0
    stored = await ContractDocument.get(cdd.id)
    assert stored.risks[0]["addressed_in_version"] == stored.version

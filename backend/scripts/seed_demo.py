"""
DEMO DATA — the Batimed chantiers for the L2 portfolio screen (ideaHack, 19 Dec 2026).

Everything this script writes is scripted demo data, not the output of a
real analysis: one public contract (OPGI-2026-14, 300 logements), 32
subcontracts, 54 CDDs and 6 supplier orders, with precomputed findings and
the project's obligations, plus two smaller chantiers from
demo_projects.py. Every document it writes carries
`demo_seed: True`, and `--remove` deletes exactly those, so it rolls back
cleanly. See the "Demo data" exception in AGENTS.md.

Dates are relative to when the seed runs, so the dashboard looks current
whenever it is (re)seeded.

Run (stack up):  make seed-demo email=you@example.com
Roll back:       make unseed-demo
"""
import argparse
import asyncio
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from beanie import init_beanie  # noqa: E402
from pymongo import AsyncMongoClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.models.documentUploaded import ContractDocument, ContractStatus, StageState, StageStatus  # noqa: E402
from app.models.organization import Membership, Organization, Role  # noqa: E402
from app.models.project import ContractRole, Obligation, ObligationKind, ObligationOrigin, Project  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.compliance_score import SCORE_VERSION  # noqa: E402

ORG_NAME = "Batimed SPA"
REFERENCE = "OPGI-2026-14"
CLIENT = "OPGI de Blida"
CONTRACT_AMOUNT = 1_800_000_000
SEED_BY = "seed-demo"

FIRST_NAMES = [
    "Karim", "Yacine", "Mohamed", "Sofiane", "Bilal", "Hamza", "Amine", "Rachid", "Nabil", "Walid",
    "Samir", "Mourad", "Djamel", "Farid", "Lotfi", "Hichem", "Redouane", "Abdelkader", "Toufik", "Mehdi",
    "Ilyes", "Riad", "Fodil", "Salim", "Omar", "Adel", "Zakaria", "Anis", "Fayçal", "Nassim",
]
LAST_NAMES = [
    "Benali", "Boudiaf", "Khelifi", "Mansouri", "Haddad", "Saidi", "Belkacem", "Cherif", "Ziani", "Rahmani",
    "Bouzid", "Meziane", "Hamidi", "Amrani", "Ferhat", "Larbi", "Toumi", "Djebbar", "Slimani", "Brahimi",
]
JOBS = ["Maçon", "Coffreur", "Ferrailleur", "Manœuvre", "Grutier", "Chef d'équipe", "Électricien", "Plombier", "Carreleur"]
TRADES = [
    "Carrelage", "Plomberie", "Électricité", "Étanchéité", "Menuiserie aluminium", "Peinture", "Ferronnerie",
    "Revêtement de façade", "Faux plafonds", "Ascenseurs", "VRD", "Chauffage", "Menuiserie bois", "Espaces verts",
    "Terrassement", "Enduits",
]
ORDERS = [
    ("Acier à béton HA", "Anatolia Steel Trading (Turquie)"),
    ("Ciment CPJ 42.5", "Cimenterie de l'Atlas"),
    ("Briques creuses", "Briqueterie du Sahel"),
    ("Sable et gravier", "Carrières de la Mitidja"),
    ("Carreaux grès cérame", "Céramiques du Littoral"),
    ("Menuiserie PVC", "Profilés Mediterranée"),
]

GOOD_MOTIF = (
    "Le présent contrat est conclu pour l'exécution des travaux de gros œuvre du lot {lot} "
    "du marché {ref} (300 logements), dont la fin est prévue le {end:%d/%m/%Y}."
)
VAGUE_MOTIF = "Le présent contrat est conclu pour les besoins du service."
# Indices (in the CDD list) of the 7 contracts with a vague reason; the first is the hero.
VAGUE_CDDS = {3, 11, 19, 26, 34, 41, 50}


def _clause(cid: str, heading: str, text: str, level: int = 1) -> dict:
    return {"clause_id": cid, "heading": heading, "text": text, "level": level}


def _cdd_finding(clause_id: str) -> dict:
    return {
        "finding_id": "demo-cdd-motif",
        "finding_type": "legal_risk",
        "domain": "legal",
        "severity": "high",
        "impact": "significant",
        "confidence_score": 0.92,
        "title": "Motif du CDD trop vague",
        "description": (
            "« Les besoins du service » ne dit pas pourquoi l'emploi est temporaire. "
            "Sans motif précis, le contrat peut être requalifié en CDI."
        ),
        "affected_clauses": [{"clause_id": clause_id, "heading": "Motif du recours", "excerpt": VAGUE_MOTIF}],
        "policy_violations": [],
        # The same articles and quotes the CDD checklist cites (law_corpus/templates/cdd-chantier.yaml).
        "law_references": [
            {"article_id": "DZ-LOI-90-11-art-12",
             "quote": "le contrat de travail précisera la durée de la relation de travail ainsi que les motifs de la durée arrêtée"},
            {"article_id": "DZ-LOI-90-11-art-14",
             "quote": "est considéré comme un contrat de travail à durée indéterminée"},
        ],
        "remediation_actions": [{
            "action_type": "rewrite_clause",
            "description": "Indiquer le chantier, le lot et la date de fin des travaux qui justifient le contrat.",
            "priority": 1,
        }],
        "business_consequence": "En cas de départ, le salarié peut réclamer les indemnités d'un CDI.",
        "source": "compliance_agent",
        "uncited": False,
    }


# A contract's category (segmenter.ContractCategory) picks its law domains:
# a CDD is under labor law, the public contract under procurement law. The
# dossier role is not a category: storing it there left every demo contract
# with only the law any contract can call for (personal data).
CATEGORY_FOR_ROLE = {"cdd": "Employment", "public": "Procurement", "subcontract": "Commercial", "order": "Commercial"}


def _contract(*, name, role, counterparty, clauses, findings, score, now, offset_days) -> dict:
    blocking = any(f["severity"] in ("critical", "high") for f in findings)
    return {
        "file_name": name,
        "file_id": "demo-seed",
        "category": CATEGORY_FOR_ROLE.get(role, "Commercial"),
        "project_role": role,
        "counterparty": counterparty,
        "clauses": clauses,
        "content": "\n\n".join(f"{c['heading']}\n{c['text']}" for c in clauses),
        "risks": findings,
        "compliance_score": score,
        "compliance_score_version": SCORE_VERSION,
        "recommendation": "REVIEW_REQUIRED" if blocking else "APPROVE",
        "executive_summary": (
            "Un point bloquant à corriger avant signature." if blocking
            else "Aucun point bloquant relevé."
        ),
        "status": ContractStatus.UNDER_REVIEW if blocking else ContractStatus.APPROVED,
        "created_at": now - timedelta(days=offset_days),
        "uploaded_at": now - timedelta(days=offset_days),
    }


def build_demo(now: datetime) -> dict:
    """The whole chantier as plain dicts. Pure, so tests can check that the
    figures add up without a database."""
    contracts: list[dict] = []
    lot_end = now + timedelta(days=40)

    contracts.append(_contract(
        name=f"Marché {REFERENCE} — 300 logements LPL", role=ContractRole.PUBLIC.value, counterparty=CLIENT,
        clauses=[
            _clause("c1", "Objet du marché", f"Réalisation de 300 logements publics locatifs, marché {REFERENCE}."),
            _clause("c2", "Montant", "Montant initial : 1 800 000 000 DA TTC."),
            _clause("c3", "Révision des prix", "Les prix sont révisables selon la formule de l'annexe 4."),
            _clause("c4", "Délai de paiement", "Le mandatement intervient dans un délai de 30 jours après constatation."),
        ],
        findings=[], score=0.94, now=now, offset_days=210,
    ))

    for i in range(32):
        trade = TRADES[i % len(TRADES)]
        lot = 1 + i % 4
        contracts.append(_contract(
            name=f"Sous-traitance {trade.lower()} — lot {lot}", role=ContractRole.SUBCONTRACT.value,
            counterparty=f"SARL {trade.split()[0]} {LAST_NAMES[i % len(LAST_NAMES)]}",
            clauses=[
                _clause("c1", "Objet", f"Travaux de {trade.lower()} du lot {lot}, marché {REFERENCE}."),
                _clause("c2", "Prix", "Prix global et forfaitaire, payable par situations mensuelles."),
                _clause("c3", "Assurances", "Le sous-traitant justifie d'une assurance responsabilité civile."),
            ],
            findings=[], score=0.9, now=now, offset_days=180 - i,
        ))

    for name, supplier in ORDERS:
        contracts.append(_contract(
            name=f"Bon de commande — {name}", role=ContractRole.ORDER.value, counterparty=supplier,
            clauses=[
                _clause("c1", "Fourniture", f"Fourniture de {name.lower()} pour le chantier {REFERENCE}."),
                _clause("c2", "Prix", "Prix ferme et non révisable."),
            ],
            findings=[], score=0.88, now=now, offset_days=150,
        ))

    cdd_ends: list[tuple[str, datetime]] = []
    for i in range(54):
        person = f"{FIRST_NAMES[i % len(FIRST_NAMES)]} {LAST_NAMES[(i * 7) % len(LAST_NAMES)]}"
        job = JOBS[i % len(JOBS)]
        end = now + timedelta(days=5 + i * 3)
        vague = i in VAGUE_CDDS
        motif = VAGUE_MOTIF if vague else GOOD_MOTIF.format(lot=1 + i % 4, ref=REFERENCE, end=end)
        contracts.append(_contract(
            name=f"CDD — {person} ({job.lower()})", role=ContractRole.CDD.value, counterparty=person,
            clauses=[
                _clause("c1", "Engagement", f"Batimed SPA engage {person} en qualité de {job.lower()}."),
                _clause("c2", "Motif du recours", motif),
                _clause("c3", "Durée", f"Le contrat prend fin le {end:%d/%m/%Y}."),
                _clause("c4", "Rémunération", "Salaire mensuel de base conforme à la grille de l'entreprise."),
            ],
            findings=[_cdd_finding("c2")] if vague else [],
            score=0.62 if vague else 0.93, now=now, offset_days=120 - i,
        ))
        if i < 3:
            cdd_ends.append((person, end))

    def ob(oid, kind, label, days, amount=None, settled=False, law=None, meta=None) -> dict:
        return Obligation(
            obligation_id=oid, kind=kind, label=label, due_date=now + timedelta(days=days), amount=amount,
            settled=settled, law_ref=law, origin=ObligationOrigin.SEEDED, meta=meta or {},
        ).model_dump()

    obligations = [
        ob("av-1", ObligationKind.AVENANT, "Avenant n°1 — fondations spéciales", -150, 120_000_000),
        ob("av-2", ObligationKind.AVENANT, "Avenant n°2 — VRD complémentaires", -90, 110_000_000),
        ob("av-3", ObligationKind.AVENANT, "Avenant n°3 — ascenseurs", -30, 76_000_000),
        ob("sit-1", ObligationKind.PAYMENT, "Situation n°1", -170, 52_000_000, settled=True),
        ob("sit-2", ObligationKind.PAYMENT, "Situation n°2", -140, 47_000_000, settled=True),
        ob("sit-3", ObligationKind.PAYMENT, "Situation n°3", -110, 44_000_000, settled=True),
        ob("sit-4", ObligationKind.PAYMENT, "Situation n°4", -74, 41_000_000, law="Décret présidentiel 15-247, art. 122"),
        ob("sit-5", ObligationKind.PAYMENT, "Situation n°5", 16, 39_000_000),
        ob("gar-1", ObligationKind.GUARANTEE, "Retenue de garantie — lot 3", 95, 8_500_000,
           law="Décret présidentiel 15-247, art. 148"),
        ob("rev-1", ObligationKind.PRICE_REVISION, "Révision des prix — acier", 12,
           law="Décret présidentiel 15-247, art. 101", meta={"index_change_pct": 18}),
        ob("rec-3", ObligationKind.DEADLINE, "Réception provisoire — lot 3", 40),
    ] + [
        ob(f"cdd-end-{n}", ObligationKind.DEADLINE, f"Fin de CDD — {person}", (end - now).days, law="Loi 90-11, art. 12")
        for n, (person, end) in enumerate(cdd_ends)
    ]

    project = {
        "reference": REFERENCE,
        "name": "300 logements LPL — Blida",
        "client": CLIENT,
        "contract_amount": CONTRACT_AMOUNT,
        "avenant_review_threshold": 0.20,
        "late_interest_rate": 0.145,
        "cdd_requalification_cost": 1_800_000,
        "obligations": obligations,
    }
    return {"project": project, "contracts": contracts, "lot_end": lot_end}


async def remove(quiet: bool = False, user_id: str | None = None) -> None:
    """Deletes demo data. With `user_id`, only that account's demo (what it
    seeded and the demo org it administers), so one person removing the
    demo on a shared server leaves everyone else's alone; without it, every
    demo_seed document (`make unseed-demo`)."""
    owner = {"created_by": user_id} if user_id else {}
    contracts = await ContractDocument.find(ContractDocument.demo_seed == True, owner).delete()  # noqa: E712
    projects = await Project.find(Project.demo_seed == True, owner).delete()  # noqa: E712
    orgs = await Organization.find(Organization.name == ORG_NAME, Organization.created_by == SEED_BY).to_list()
    if user_id:
        mine = {m.org_id for m in await Membership.find(Membership.user_id == user_id).to_list()}
        orgs = [o for o in orgs if str(o.id) in mine]
    for org in orgs:
        await Membership.find(Membership.org_id == str(org.id)).delete()
        await org.delete()
    if not quiet:
        print(f"Removed demo data: {getattr(contracts, 'deleted_count', 0)} contracts, "
              f"{getattr(projects, 'deleted_count', 0)} project(s), {len(orgs)} org(s).")


async def seed(email: str) -> None:
    user = await User.find_one(User.email == email)
    if not user:
        raise SystemExit(f"No account with email {email}: register in the app first.")

    await remove(quiet=True, user_id=str(user.id))  # reseeding replaces, so the dates stay current
    now = datetime.utcnow()
    data = build_demo(now)

    org = Organization(name=ORG_NAME, created_by=SEED_BY)
    await org.insert()
    await Membership(user_id=str(user.id), org_id=str(org.id), role=Role.ADMIN).insert()

    from scripts.demo_projects import build_more_projects

    # Batimed's hero chantier first: the Chantiers list shows them in this order.
    for item in [data, *build_more_projects(now)]:
        project = await _insert_project(item, org, user)
        print(f"Seeded {ORG_NAME}: project {project.reference} ({project.id}), {len(item['contracts'])} contracts, "
              f"for {email}. Open /projects/{project.id}")


async def _insert_project(item: dict, org: Organization, user: User) -> Project:
    project = Project(org_id=str(org.id), created_by=str(user.id), demo_seed=True, **item["project"])
    await project.insert()

    done = StageState(status=StageStatus.DONE)
    ids_by_name: dict[str, str] = {}
    for c in item["contracts"]:
        doc = ContractDocument(
            **c, org_id=str(org.id), created_by=str(user.id), project_id=str(project.id),
            extraction=done, compliance=done, demo_seed=True,
        )
        await doc.insert()
        ids_by_name[c["file_name"]] = str(doc.id)

    # Link obligations back to their contracts so every row opens one.
    public_id = next(i for n, i in ids_by_name.items() if n.startswith("Marché"))
    for o in project.obligations:
        o.contract_id = public_id
        if o.label.startswith("Fin de CDD — "):
            person = o.label.removeprefix("Fin de CDD — ")
            o.contract_id = next((i for n, i in ids_by_name.items() if n.startswith(f"CDD — {person}")), public_id)
    await project.save()
    return project


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--email", help="account that gets admin access to the demo org")
    parser.add_argument("--remove", action="store_true", help="delete every demo_seed document")
    args = parser.parse_args()
    if not args.remove and not args.email:
        parser.error("--email is required unless --remove")

    client = AsyncMongoClient(settings.MONGO_URI)
    await init_beanie(
        database=client[settings.MONGO_DB],
        document_models=[ContractDocument, Project, Organization, Membership, User],
    )
    try:
        await (remove() if args.remove else seed(args.email))
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())

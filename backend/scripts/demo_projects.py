"""
DEMO DATA — two more Batimed chantiers for the Chantiers list (ideaHack, 19 Dec 2026).

Batimed's hero chantier (OPGI-2026-14) lives in seed_demo.py and stays
first. These two give the list a realistic portfolio, each with a
different story the dashboard tells on its own:

  - DEP-TIP-2025-07, a lycée nearly finished: the avenants have passed
    the 20 % review threshold, one situation is late and the retention
    is released in a few days.
  - DRE-MED-2026-03, a water network just started: healthy, one
    subcontract without a late-work penalty, a price revision coming.

Written by seed_demo.py's `seed`, with `demo_seed: True` like the rest,
so `make unseed-demo` removes them too. Pure builders, so tests can check
the figures without a database.
"""
from datetime import datetime, timedelta

from app.models.project import (
    ContractRole,
    Obligation,
    ObligationKind,
    ObligationOrigin,
)
from scripts.seed_demo import (
    FIRST_NAMES,
    JOBS,
    LAST_NAMES,
    VAGUE_MOTIF,
    _cdd_finding,
    _clause,
    _contract,
)

PUBLIC = ContractRole.PUBLIC.value
SUBCONTRACT = ContractRole.SUBCONTRACT.value
CDD = ContractRole.CDD.value
ORDER = ContractRole.ORDER.value


def _ob(now, oid, kind, label, days, amount=None, settled=False, law=None, meta=None) -> dict:
    return Obligation(
        obligation_id=oid, kind=kind, label=label, due_date=now + timedelta(days=days), amount=amount,
        settled=settled, law_ref=law, origin=ObligationOrigin.SEEDED, meta=meta or {},
    ).model_dump()


def _penalty_finding(clause_id: str, excerpt: str) -> dict:
    return {
        "finding_id": "demo-st-penalite",
        "finding_type": "legal_risk",
        "domain": "legal",
        "severity": "high",
        "impact": "significant",
        "confidence_score": 0.9,
        "title": "Aucune pénalité de retard",
        "description": (
            "Le contrat fixe un délai mais rien ne se passe si le sous-traitant le dépasse. "
            "Les pénalités que le client vous appliquera resteront à votre charge."
        ),
        "affected_clauses": [{"clause_id": clause_id, "heading": "Délai", "excerpt": excerpt}],
        "policy_violations": [],
        "law_references": [
            {"article_id": "DZ-DP-15-247-art-144",
             "quote": "les modalités d’application des pénalités financières, le cas échéant"},
        ],
        "remediation_actions": [{
            "action_type": "add_clause",
            "description": "Ajouter une pénalité par jour de retard, au moins égale à celle du marché principal.",
            "priority": 1,
        }],
        "business_consequence": "Un retard du sous-traitant se paie sur votre marge.",
        "source": "compliance_agent",
        "uncited": False,
    }


def _cdds(*, now, count, vague, ref, site, offset, start_days, step_days, age_days) -> tuple[list[dict], list]:
    """CDDs for one chantier. `offset` shifts the names so each chantier has
    its own people; indices in `vague` get the vague motif and its finding."""
    contracts, ends = [], []
    for i in range(count):
        k = i + offset
        person = f"{FIRST_NAMES[k % len(FIRST_NAMES)]} {LAST_NAMES[(k * 3 + 1) % len(LAST_NAMES)]}"
        job = JOBS[k % len(JOBS)]
        end = now + timedelta(days=start_days + i * step_days)
        is_vague = i in vague
        motif = VAGUE_MOTIF if is_vague else (
            f"Le présent contrat est conclu pour l'exécution des travaux du chantier {site} "
            f"(marché {ref}), dont la fin est prévue le {end:%d/%m/%Y}."
        )
        contracts.append(_contract(
            name=f"CDD — {person} ({job.lower()})", role=CDD, counterparty=person,
            clauses=[
                _clause("c1", "Engagement", f"Batimed SPA engage {person} en qualité de {job.lower()}."),
                _clause("c2", "Motif du recours", motif),
                _clause("c3", "Durée", f"Le contrat prend fin le {end:%d/%m/%Y}."),
                _clause("c4", "Rémunération", "Salaire mensuel de base conforme à la grille de l'entreprise."),
            ],
            findings=[_cdd_finding("c2")] if is_vague else [],
            score=0.62 if is_vague else 0.93, now=now, offset_days=age_days - i,
        ))
        ends.append((person, end))
    return contracts, ends


def build_lycee(now: datetime) -> dict:
    """Lycée 1000 places, Koléa: nearly finished, avenants past the threshold."""
    ref, client, amount = "DEP-TIP-2025-07", "Direction des équipements publics de Tipaza", 480_000_000
    contracts = [_contract(
        name=f"Marché {ref} — Lycée 1000 places, Koléa", role=PUBLIC, counterparty=client,
        clauses=[
            _clause("c1", "Objet du marché", f"Réalisation d'un lycée de 1000 places à Koléa, marché {ref}."),
            _clause("c2", "Montant", "Montant initial : 480 000 000 DA TTC."),
            _clause("c3", "Révision des prix", "Les prix sont fermes et actualisables."),
            _clause("c4", "Retenue de garantie", "Une retenue de garantie de 5 % est opérée sur chaque situation."),
        ],
        findings=[], score=0.95, now=now, offset_days=540,
    )]
    trades = ["Gros œuvre", "Étanchéité", "Menuiserie aluminium", "Électricité", "Plomberie",
              "Peinture", "Faux plafonds", "VRD", "Équipements de laboratoire"]
    for i, trade in enumerate(trades):
        contracts.append(_contract(
            name=f"Sous-traitance {trade.lower()} — lycée Koléa", role=SUBCONTRACT,
            counterparty=f"SARL {trade.split()[0]} {LAST_NAMES[(i + 5) % len(LAST_NAMES)]}",
            clauses=[
                _clause("c1", "Objet", f"Travaux de {trade.lower()} du lycée de Koléa, marché {ref}."),
                _clause("c2", "Prix", "Prix global et forfaitaire, payable par situations mensuelles."),
                _clause("c3", "Pénalités", "Une pénalité de 1/1000 du montant par jour de retard est appliquée."),
            ],
            findings=[], score=0.91, now=now, offset_days=500 - i * 12,
        ))
    for name, supplier in [("Rond à béton", "Tosyali Algérie"), ("Ciment CEM II", "Lafarge Algérie"),
                           ("Mobilier scolaire", "Bureautique du Centre")]:
        contracts.append(_contract(
            name=f"Bon de commande — {name}", role=ORDER, counterparty=supplier,
            clauses=[
                _clause("c1", "Fourniture", f"Fourniture de {name.lower()} pour le chantier {ref}."),
                _clause("c2", "Prix", "Prix ferme et non révisable."),
            ],
            findings=[], score=0.9, now=now, offset_days=420,
        ))
    cdds, ends = _cdds(now=now, count=14, vague={2, 9}, ref=ref, site="du lycée de Koléa", offset=11,
                       start_days=9, step_days=4, age_days=300)
    contracts += cdds

    obligations = [
        _ob(now, "av-1", ObligationKind.AVENANT, "Avenant n°1 — fondations renforcées", -400, 52_000_000),
        _ob(now, "av-2", ObligationKind.AVENANT, "Avenant n°2 — salle de sport", -210, 38_000_000),
        _ob(now, "av-3", ObligationKind.AVENANT, "Avenant n°3 — clôture et guérite", -45, 20_400_000),
        _ob(now, "sit-6", ObligationKind.PAYMENT, "Situation n°6", -120, 44_000_000, settled=True),
        _ob(now, "sit-7", ObligationKind.PAYMENT, "Situation n°7", -80, 36_000_000, settled=True),
        _ob(now, "sit-8", ObligationKind.PAYMENT, "Situation n°8", -21, 18_600_000,
            law="Décret présidentiel 15-247, art. 122"),
        _ob(now, "gar-1", ObligationKind.GUARANTEE, "Retenue de garantie — 5 % du marché", 6, 24_000_000,
            law="Décret présidentiel 15-247, art. 148"),
        _ob(now, "rec-def", ObligationKind.DEADLINE, "Réception définitive du lycée", 6),
        _ob(now, "rentree", ObligationKind.DEADLINE, "Remise des clés pour la rentrée de février", 45),
    ] + [
        _ob(now, f"cdd-end-{n}", ObligationKind.DEADLINE, f"Fin de CDD — {person}", (end - now).days,
            law="Loi 90-11, art. 12")
        for n, (person, end) in enumerate(ends[:2])
    ]
    project = {
        "reference": ref, "name": "Lycée 1000 places — Koléa", "client": client, "contract_amount": amount,
        "avenant_review_threshold": 0.20, "late_interest_rate": 0.145, "cdd_requalification_cost": 1_800_000,
        "obligations": obligations,
    }
    return {"project": project, "contracts": contracts}


def build_reseau(now: datetime) -> dict:
    """Water network, Médéa: just started, healthy, one subcontract to fix."""
    ref, client, amount = "DRE-MED-2026-03", "Direction des ressources en eau de Médéa", 260_000_000
    contracts = [_contract(
        name=f"Marché {ref} — Réseau d'eau potable, Médéa", role=PUBLIC, counterparty=client,
        clauses=[
            _clause("c1", "Objet du marché", f"Réhabilitation de 18 km de réseau d'eau potable à Médéa, marché {ref}."),
            _clause("c2", "Montant", "Montant initial : 260 000 000 DA TTC."),
            _clause("c3", "Révision des prix", "Les prix sont révisables selon la formule de l'annexe 2."),
            _clause("c4", "Caution", "Une caution de bonne exécution de 5 % est remise à la signature."),
        ],
        findings=[], score=0.96, now=now, offset_days=45,
    )]
    no_penalty = "Les travaux sont exécutés dans un délai de quatre (4) mois à compter de l'ordre de service."
    for i, trade in enumerate(["Terrassement", "Pose de conduites", "Génie civil des regards",
                               "Essais et désinfection", "Réfection de chaussée"]):
        flagged = trade == "Pose de conduites"
        contracts.append(_contract(
            name=f"Sous-traitance {trade.lower()} — réseau Médéa", role=SUBCONTRACT,
            counterparty=f"EURL {trade.split()[0]} {LAST_NAMES[(i + 12) % len(LAST_NAMES)]}",
            clauses=[
                _clause("c1", "Objet", f"Travaux de {trade.lower()} du réseau d'eau de Médéa, marché {ref}."),
                _clause("c2", "Prix", "Prix unitaires du bordereau, payables par situations mensuelles."),
                _clause("c3", "Délai", no_penalty if flagged else
                        f"{no_penalty} Tout retard entraîne une pénalité de 1/1000 du montant par jour."),
            ],
            findings=[_penalty_finding("c3", no_penalty)] if flagged else [],
            score=0.68 if flagged else 0.92, now=now, offset_days=30 - i * 3,
        ))
    for name, supplier in [("Conduites acier DN 300", "Anabib"), ("Vannes et raccords", "Hydro-Équipement Médéa"),
                           ("Gravier et sable", "Carrières du Titteri"), ("Bitume", "Naftal")]:
        contracts.append(_contract(
            name=f"Bon de commande — {name}", role=ORDER, counterparty=supplier,
            clauses=[
                _clause("c1", "Fourniture", f"Fourniture de {name.lower()} pour le chantier {ref}."),
                _clause("c2", "Prix", "Prix révisable selon l'index de l'acier." if "acier" in name
                        else "Prix ferme et non révisable."),
            ],
            findings=[], score=0.9, now=now, offset_days=28,
        ))
    cdds, ends = _cdds(now=now, count=8, vague=set(), ref=ref, site="du réseau d'eau de Médéa", offset=25,
                       start_days=60, step_days=7, age_days=25)
    contracts += cdds

    obligations = [
        _ob(now, "av-1", ObligationKind.AVENANT, "Avenant n°1 — 1 km de réseau supplémentaire", -10, 10_400_000),
        _ob(now, "sit-1", ObligationKind.PAYMENT, "Situation n°1", 12, 21_000_000,
            law="Décret présidentiel 15-247, art. 122"),
        _ob(now, "gar-1", ObligationKind.GUARANTEE, "Caution de bonne exécution — 5 %", 320, 13_000_000,
            law="Décret présidentiel 15-247, art. 130"),
        _ob(now, "rev-1", ObligationKind.PRICE_REVISION, "Révision des prix — conduites acier", 20,
            law="Décret présidentiel 15-247, art. 101", meta={"index_change_pct": 11}),
        _ob(now, "ech-1", ObligationKind.DEADLINE, "Fin des travaux — tranche 1 (6 km)", 75),
    ] + [
        _ob(now, f"cdd-end-{n}", ObligationKind.DEADLINE, f"Fin de CDD — {person}", (end - now).days,
            law="Loi 90-11, art. 12")
        for n, (person, end) in enumerate(ends[:1])
    ]
    project = {
        "reference": ref, "name": "Réseau d'eau potable — Médéa", "client": client, "contract_amount": amount,
        "avenant_review_threshold": 0.20, "late_interest_rate": 0.145, "cdd_requalification_cost": 1_800_000,
        "obligations": obligations,
    }
    return {"project": project, "contracts": contracts}


def build_more_projects(now: datetime) -> list[dict]:
    """In the order the Chantiers list shows them, after Batimed's hero chantier."""
    return [build_lycee(now), build_reseau(now)]

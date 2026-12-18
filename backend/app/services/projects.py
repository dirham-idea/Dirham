"""L2 portfolio: one project's contracts and obligations, turned into the
few insights a manager acts on (money at stake, what to do next).

The computing functions are pure (plain values in, plain dicts out) so
they are unit-tested without a database; `project_dashboard` only loads.
"""
import math
from datetime import datetime
from typing import Iterable, Optional

from beanie import PydanticObjectId
from beanie.operators import In

from app.models.documentUploaded import ContractDocument
from app.models.organization import Membership
from app.models.project import ContractRole, Obligation, ObligationKind, Project

OPEN_SEVERITIES = {"critical", "high"}
UPCOMING_LIMIT = 5


def open_findings(risks: Optional[list[dict]]) -> list[dict]:
    """High or critical findings a later clause edit has not addressed."""
    return [
        f for f in risks or []
        if str(f.get("severity")) in OPEN_SEVERITIES and not f.get("addressed_in_version")
    ]


def avenant_insight(obligations: Iterable[Obligation], contract_amount: float, threshold: float) -> dict:
    avenants = [o for o in obligations if o.kind == ObligationKind.AVENANT]
    total = sum(o.amount or 0 for o in avenants)
    share = total / contract_amount if contract_amount else 0.0
    return {
        "count": len(avenants),
        "total": total,
        "share": share,
        "threshold": threshold,
        "headroom": max(0.0, threshold - share),
        "needs_review": share >= threshold,
        "items": [
            {"label": o.label, "amount": o.amount or 0, "date": o.due_date, "contract_id": o.contract_id}
            for o in sorted(avenants, key=lambda o: o.due_date or datetime.min)
        ],
        "law_ref": "Décret présidentiel 15-247, art. 136",
    }


def unpaid_insight(obligations: Iterable[Obligation], rate: float, now: datetime) -> dict:
    items = []
    for o in obligations:
        if o.kind != ObligationKind.PAYMENT or o.settled or not o.due_date or o.due_date > now:
            continue
        days = (now - o.due_date).days
        interest = (o.amount or 0) * rate * days / 365
        items.append({
            "obligation_id": o.obligation_id,
            "label": o.label,
            "amount": o.amount or 0,
            "due_date": o.due_date,
            "days_late": days,
            "interest": interest,
            "contract_id": o.contract_id,
        })
    items.sort(key=lambda i: i["days_late"], reverse=True)
    return {
        "items": items,
        "total": sum(i["amount"] for i in items),
        "interest": sum(i["interest"] for i in items),
        "oldest_days": items[0]["days_late"] if items else 0,
        "law_ref": "Décret présidentiel 15-247, art. 122",
    }


def guarantee_insight(obligations: Iterable[Obligation]) -> dict:
    held = [o for o in obligations if o.kind == ObligationKind.GUARANTEE and not o.settled]
    release = min((o.due_date for o in held if o.due_date), default=None)
    return {
        "count": len(held),
        "total": sum(o.amount or 0 for o in held),
        "next_release": release,
        "release_label": next((o.label for o in held if o.due_date == release), None),
        "law_ref": "Décret présidentiel 15-247, art. 148",
    }


def upcoming_deadlines(obligations: Iterable[Obligation], now: datetime) -> list[dict]:
    kinds = {ObligationKind.DEADLINE, ObligationKind.PRICE_REVISION, ObligationKind.GUARANTEE}
    rows = [
        {
            "obligation_id": o.obligation_id,
            "kind": o.kind.value,
            "label": o.label,
            "due_date": o.due_date,
            "days_left": math.ceil((o.due_date - now).total_seconds() / 86400),
            "contract_id": o.contract_id,
            "law_ref": o.law_ref,
            "meta": o.meta,
        }
        for o in obligations
        if o.kind in kinds and not o.settled and o.due_date and o.due_date >= now
    ]
    rows.sort(key=lambda r: r["due_date"])
    return rows[:UPCOMING_LIMIT]


def contract_rows(contracts: Iterable[ContractDocument]) -> list[dict]:
    rows = []
    for c in contracts:
        findings = open_findings(c.risks)
        rows.append({
            "id": str(c.id),
            "name": c.file_name,
            "role": c.project_role,
            "counterparty": c.counterparty,
            "status": c.status.value if hasattr(c.status, "value") else c.status,
            "compliance_score": c.compliance_score,
            "open_findings": len(findings),
            "top_finding": findings[0].get("title") if findings else None,
        })
    return rows


def cdd_insight(rows: list[dict], cost_per_contract: float) -> dict:
    cdds = [r for r in rows if r["role"] == ContractRole.CDD.value]
    flagged = [r for r in cdds if r["open_findings"]]
    return {
        "total": len(cdds),
        "flagged": len(flagged),
        "flagged_ids": [r["id"] for r in flagged],
        "risk": len(flagged) * cost_per_contract,
        "law_ref": "Loi 90-11, art. 12 et 14",
    }


def build_dashboard(project: Project, contracts: list[ContractDocument], now: datetime) -> dict:
    rows = contract_rows(contracts)
    avenants = avenant_insight(project.obligations, project.contract_amount, project.avenant_review_threshold)
    unpaid = unpaid_insight(project.obligations, project.late_interest_rate, now)
    guarantees = guarantee_insight(project.obligations)
    cdds = cdd_insight(rows, project.cdd_requalification_cost)
    tree = {role.value: sum(1 for r in rows if r["role"] == role.value) for role in ContractRole}
    # The headline: money that is owed, held or exposed right now.
    at_stake = {
        "unpaid": unpaid["total"],
        "interest": unpaid["interest"],
        "guarantees": guarantees["total"],
        "cdd_risk": cdds["risk"],
    }
    return {
        "project": {
            "id": str(project.id),
            "reference": project.reference,
            "name": project.name,
            "client": project.client,
            "contract_amount": project.contract_amount,
        },
        "at_stake": {**at_stake, "total": sum(at_stake.values())},
        "avenants": avenants,
        "unpaid": unpaid,
        "guarantees": guarantees,
        "cdds": cdds,
        "deadlines": upcoming_deadlines(project.obligations, now),
        "tree": tree,
        "contracts": rows,
        "computed_at": now,
    }


async def user_org_ids(user_id: str) -> list[str]:
    return [m.org_id for m in await Membership.find(Membership.user_id == user_id).to_list()]


async def list_projects(user_id: str) -> list[Project]:
    org_ids = await user_org_ids(user_id)
    return await Project.find(In(Project.org_id, org_ids)).to_list()


async def get_project_for_user(project_id: str, user_id: str) -> Optional[Project]:
    """None when it doesn't exist or the caller isn't in its org: both are
    a 404 to the caller, so a project's existence isn't leaked."""
    try:
        project = await Project.get(PydanticObjectId(project_id))
    except Exception:
        return None
    if not project or project.org_id not in await user_org_ids(user_id):
        return None
    return project


async def project_dashboard(project: Project, now: Optional[datetime] = None) -> dict:
    contracts = await ContractDocument.find(
        ContractDocument.project_id == str(project.id),
        ContractDocument.org_id == project.org_id,
    ).to_list()
    return build_dashboard(project, contracts, now or datetime.utcnow())


def claim_letter(project: Project, item: dict, now: datetime) -> str:
    """A plain French reminder for one unpaid situation, filled from the
    computed figures. A template, not generated text, so it is instant and
    says only what the numbers say."""
    def dzd(v: float) -> str:
        return f"{v:,.0f}".replace(",", " ") + " DA"

    return (
        f"Objet : Relance pour paiement — {item['label']} — Marché {project.reference}\n\n"
        f"À l'attention de : {project.client}\n\n"
        "Madame, Monsieur,\n\n"
        f"Nous constatons que la somme de {dzd(item['amount'])}, due au titre de {item['label']} "
        f"depuis le {item['due_date']:%d/%m/%Y}, reste impayée à ce jour, soit {item['days_late']} jours de retard.\n\n"
        f"Conformément aux dispositions du marché et à l'article 122 du décret présidentiel 15-247, "
        f"ce retard ouvre droit à des intérêts moratoires, estimés à {dzd(item['interest'])} au {now:%d/%m/%Y}.\n\n"
        "Nous vous prions de bien vouloir procéder au mandatement de cette somme dans les meilleurs délais, "
        "intérêts moratoires compris.\n\n"
        "Veuillez agréer, Madame, Monsieur, l'expression de nos salutations distinguées.\n"
    )

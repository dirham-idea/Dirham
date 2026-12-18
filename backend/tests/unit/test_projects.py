"""L2 portfolio insights (services/projects.py) and the demo seed's figures."""
from datetime import datetime, timedelta

from app.models.project import Obligation, ObligationKind
from app.services.projects import (
    avenant_insight,
    cdd_insight,
    guarantee_insight,
    open_findings,
    unpaid_insight,
    upcoming_deadlines,
)

NOW = datetime(2026, 12, 19, 9, 0)


def ob(oid, kind, days, amount=None, settled=False, **kw):
    return Obligation(obligation_id=oid, kind=kind, label=oid, due_date=NOW + timedelta(days=days),
                      amount=amount, settled=settled, **kw)


def test_avenant_share_and_headroom():
    obs = [ob("a1", ObligationKind.AVENANT, -10, 200), ob("a2", ObligationKind.AVENANT, -5, 140),
           ob("p", ObligationKind.PAYMENT, -5, 999)]
    out = avenant_insight(obs, contract_amount=2000, threshold=0.20)
    assert out["total"] == 340
    assert round(out["share"], 3) == 0.17
    assert round(out["headroom"], 3) == 0.03
    assert out["needs_review"] is False
    assert avenant_insight(obs, 1000, 0.20)["needs_review"] is True


def test_unpaid_counts_only_overdue_unsettled_payments_with_interest():
    obs = [
        ob("late", ObligationKind.PAYMENT, -73, 36_500_000),
        ob("paid", ObligationKind.PAYMENT, -100, 10, settled=True),
        ob("future", ObligationKind.PAYMENT, 10, 10),
    ]
    out = unpaid_insight(obs, rate=0.10, now=NOW)
    assert [i["obligation_id"] for i in out["items"]] == ["late"]
    assert out["total"] == 36_500_000
    assert out["oldest_days"] == 73
    assert round(out["interest"]) == 730_000  # 36.5M x 10% x 73/365


def test_guarantees_and_deadlines():
    obs = [
        ob("g1", ObligationKind.GUARANTEE, 90, 5), ob("g2", ObligationKind.GUARANTEE, 30, 3),
        ob("g-old", ObligationKind.GUARANTEE, 10, 100, settled=True),
        ob("d1", ObligationKind.DEADLINE, 3), ob("r1", ObligationKind.PRICE_REVISION, 12),
        ob("past", ObligationKind.DEADLINE, -1),
    ]
    g = guarantee_insight(obs)
    assert g["total"] == 8 and g["release_label"] == "g2"
    assert [r["obligation_id"] for r in upcoming_deadlines(obs, NOW)] == ["d1", "r1", "g2", "g1"]


def test_open_findings_skip_addressed_and_minor():
    risks = [
        {"severity": "high"},
        {"severity": "high", "addressed_in_version": 3},
        {"severity": "medium"},
        {"severity": "critical"},
    ]
    assert len(open_findings(risks)) == 2
    assert open_findings(None) == []


def test_cdd_insight_counts_flagged_cdds_only():
    rows = [
        {"id": "1", "role": "cdd", "open_findings": 1},
        {"id": "2", "role": "cdd", "open_findings": 0},
        {"id": "3", "role": "subcontract", "open_findings": 2},
    ]
    out = cdd_insight(rows, cost_per_contract=1_000)
    assert (out["total"], out["flagged"], out["flagged_ids"], out["risk"]) == (2, 1, ["1"], 1_000)


def test_demo_seed_figures_add_up():
    from scripts.seed_demo import build_demo

    data = build_demo(NOW)
    roles = [c["project_role"] for c in data["contracts"]]
    assert (roles.count("public"), roles.count("subcontract"), roles.count("cdd"), roles.count("order")) == (1, 32, 54, 6)
    flagged = [c for c in data["contracts"] if c["project_role"] == "cdd" and open_findings(c["risks"])]
    assert len(flagged) == 7

    obs = [Obligation(**o) for o in data["project"]["obligations"]]
    av = avenant_insight(obs, data["project"]["contract_amount"], 0.20)
    assert round(av["share"], 2) == 0.17
    unpaid = unpaid_insight(obs, data["project"]["late_interest_rate"], NOW)
    assert unpaid["total"] == 41_000_000 and unpaid["oldest_days"] == 74
    assert all(o.origin.value == "seeded" for o in obs)


def test_more_demo_projects_tell_their_own_story():
    from app.models.documentUploaded import ContractDocument
    from app.models.project import Project
    from app.services.projects import build_dashboard
    from scripts.demo_projects import build_more_projects
    from scripts.seed_demo import build_demo

    hero, lycee, reseau = build_demo(NOW), *build_more_projects(NOW)
    refs = [d["project"]["reference"] for d in (hero, lycee, reseau)]
    assert refs == ["OPGI-2026-14", "DEP-TIP-2025-07", "DRE-MED-2026-03"]

    def dash(d):
        fields = {**d["project"], "obligations": [Obligation(**o) for o in d["project"]["obligations"]]}
        project = Project.model_construct(id="p", org_id="o", **fields)
        contracts = [ContractDocument.model_construct(id=str(i), **c) for i, c in enumerate(d["contracts"])]
        return build_dashboard(project, contracts, NOW)

    ly = dash(lycee)
    assert ly["avenants"]["needs_review"] and round(ly["avenants"]["share"], 2) == 0.23
    assert ly["unpaid"]["total"] == 18_600_000 and ly["unpaid"]["oldest_days"] == 21
    assert (ly["cdds"]["total"], ly["cdds"]["flagged"]) == (14, 2)
    assert ly["guarantees"]["total"] == 24_000_000
    assert round(ly["at_stake"]["total"] / 1e6, 1) == 46.4

    re = dash(reseau)
    assert re["unpaid"]["total"] == 0 and re["cdds"]["flagged"] == 0
    assert not re["avenants"]["needs_review"] and round(re["avenants"]["share"], 2) == 0.04
    assert [c["name"] for c in re["contracts"] if c["open_findings"]] == ["Sous-traitance pose de conduites — réseau Médéa"]
    assert any(d["kind"] == "price_revision" for d in re["deadlines"])
    assert re["at_stake"]["total"] == 13_000_000

    # Each chantier has its own people, so CDD-end obligations link to the right contract.
    names = [{c["counterparty"] for c in d["contracts"] if c["project_role"] == "cdd"} for d in (hero, lycee, reseau)]
    assert not (names[1] & names[2])

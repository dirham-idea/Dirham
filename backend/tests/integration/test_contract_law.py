"""GET /contract/{id}/law (#27, FR-LAW-08): the law slice the last check
used, org-scoped, with the graph stubbed."""
from types import SimpleNamespace

from app.api import contract as contract_api
from app.exceptions import LLMUnavailable
from app.models.documentUploaded import ContractDocument
from app.models.organization import Membership, Organization, Role
from tests.conftest import register

LAW_CHECK = {
    "jurisdiction": "DZ", "articles": 2, "skipped": None, "failed": False, "rule_findings": 0,
    "citations": {"checked": 1, "kept": 1, "dropped": 0, "dropped_details": [], "uncited": []},
    "used": [{"article_id": "DZ-LOI-18-07-art-44", "role": "retrieved", "clause_ids": ["3"], "replaced": None},
             {"article_id": "DZ-LOI-18-07-art-43", "role": "referenced", "clause_ids": ["3"], "replaced": None}],
}
RISK = {"finding_id": "COMP-001", "title": "Transfer abroad", "severity": "high", "source": "compliance_agent",
        "affected_clauses": [{"clause_id": "3"}], "law_references": [{"article_id": "DZ-LOI-18-07-art-44", "quote": "q"}]}
LAW = {"law_id": "DZ-LOI-18-07", "kind": "loi", "number": "18-07", "title_fr": "Protection des données",
       "title_ar": None, "jo_ref": "JO n°34 du 2018-06-10", "signature_date": "2018-06-10", "consolidated": False}


def _record(n, out=()):
    article = {"article_id": f"DZ-LOI-18-07-art-{n}", "law_id": "DZ-LOI-18-07", "number": n, "text_fr": f"Texte {n}",
               "text_ar": None, "source_url_fr": "https://joradp.dz/F.pdf#page=17", "source_url_ar": None,
               "review_status": "draft", "in_force": True, "needs_review_ar": []}
    return {"article": article, "law": LAW, "repealed": False, "out": list(out), "law_amended_by": ["DZ-LOI-25-11"]}


class FakeDriver:
    def __init__(self):
        self.params = None

    async def execute_query(self, query, params, database_=None):
        self.params = params
        return SimpleNamespace(records=[_record(44, [{"type": "REFERS_TO", "to": "DZ-LOI-18-07-art-43"}]), _record(43)])


async def _contract(owner_id, **fields):
    org = Organization(name="Acme", created_by=owner_id)
    await org.insert()
    await Membership(user_id=owner_id, org_id=str(org.id), role=Role.VIEWER).insert()
    c = ContractDocument(file_name="dpa.txt", file_id="f", content="v1", org_id=str(org.id), created_by=owner_id, **fields)
    await c.insert()
    return c


async def test_returns_the_slice_with_articles_edges_and_findings(api, monkeypatch):
    driver = FakeDriver()

    async def factory():
        return driver

    monkeypatch.setattr(contract_api.LawGraph, "driver", factory)
    owner = await register(api)
    c = await _contract(owner["id"], law_check=LAW_CHECK, risks=[RISK])

    res = await api.get(f"/contract/{c.id}/law")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["checked"] is True and driver.params == {"ids": ["DZ-LOI-18-07-art-43", "DZ-LOI-18-07-art-44"]}
    assert [(a["number"], a["role"], a["clause_ids"]) for a in body["articles"]] == [(44, "retrieved", ["3"]), (43, "referenced", ["3"])]
    first = body["articles"][0]
    assert (first["law_label"], first["jo_ref"], first["amended_by"], first["repealed"]) == ("Loi 18-07", "JO n°34 du 2018-06-10", ["DZ-LOI-25-11"], False)
    assert body["edges"] == [{"from": "DZ-LOI-18-07-art-44", "to": "DZ-LOI-18-07-art-43", "type": "REFERS_TO"}]
    assert body["findings"] == [{"finding_id": "COMP-001", "title": "Transfer abroad", "severity": "high", "source": "compliance_agent",
                                 "uncited": False, "clause_ids": ["3"], "cites": ["DZ-LOI-18-07-art-44"]}]


async def test_unchecked_contract_is_not_checked_without_touching_the_graph(api, monkeypatch):
    async def boom():
        raise AssertionError("graph queried")

    monkeypatch.setattr(contract_api.LawGraph, "driver", boom)
    owner = await register(api)
    c = await _contract(owner["id"])
    body = (await api.get(f"/contract/{c.id}/law")).json()
    assert body == {"checked": False, "law_check": None, "articles": [], "edges": [], "findings": []}


async def test_graph_down_is_an_error_not_an_empty_slice(api, monkeypatch):
    async def down():
        raise LLMUnavailable("Neo4j unreachable")

    monkeypatch.setattr(contract_api.LawGraph, "driver", down)
    owner = await register(api)
    c = await _contract(owner["id"], law_check=LAW_CHECK, risks=[RISK])
    res = await api.get(f"/contract/{c.id}/law")
    assert res.status_code == 502 and "Neo4j" in res.json()["error"]["message"]


async def test_non_member_is_refused(api, make_client):
    owner = await register(api)
    c = await _contract(owner["id"], law_check=LAW_CHECK, risks=[RISK])
    outsider = make_client()
    await register(outsider)
    assert (await outsider.get(f"/contract/{c.id}/law")).status_code == 403

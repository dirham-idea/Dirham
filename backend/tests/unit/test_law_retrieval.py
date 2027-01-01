"""services/law_retrieval.py (#25, FR-LAW-05): expansion rules on stubbed
graph rows, the law prompt block, failure semantics and finding rows."""
import json
from types import SimpleNamespace

import pytest

from app.config import settings
from app.exceptions import LLMUnavailable
from app.services import law_retrieval as lr
from app.services.retrieval import Hit, Retrieval


def _art(n, law="DZ-LOI-18-07", **extra):
    return {"article_id": f"{law}-art-{n}", "law_id": law, "number": n, "text_fr": f"Texte {n}",
            "source_url_fr": f"https://joradp.dz/F.pdf#page={n}", "review_status": "reviewed", **extra}


LAW = {"law_id": "DZ-LOI-18-07", "title_fr": "Loi 18-07", "jo_ref": "JO n°34 du 2018-06-10"}


def _row(seed, current=None, refs=(), article_repealed=False, law_repealed=False):
    return {"seed": seed, "current": current or _art(int(seed.rsplit("-", 1)[1])), "law": LAW,
            "article_repealed": article_repealed, "law_repealed": law_repealed, "refs": list(refs)}


# ---- expansion rules --------------------------------------------------------

def test_repealed_article_or_law_is_dropped():
    seeds = {"DZ-LOI-18-07-art-1": 0.9, "DZ-LOI-18-07-art-2": 0.8, "DZ-LOI-18-07-art-3": 0.7}
    rows = [
        _row("DZ-LOI-18-07-art-1"),
        _row("DZ-LOI-18-07-art-2", article_repealed=True),
        _row("DZ-LOI-18-07-art-3", law_repealed=True),
    ]
    articles, dropped = lr.apply_expansion(seeds, rows, max_articles=10)
    assert [a.article_id for a in articles] == ["DZ-LOI-18-07-art-1"]
    assert dropped == ["DZ-LOI-18-07-art-2", "DZ-LOI-18-07-art-3"]


def test_amended_article_is_swapped_for_its_current_version():
    newer = _art(7, law="DZ-LOI-25-11", text_fr="Nouvelle rédaction")
    articles, _ = lr.apply_expansion({"DZ-LOI-18-07-art-7": 0.9}, [_row("DZ-LOI-18-07-art-7", current=newer)], 10)
    (a,) = articles
    assert a.article_id == "DZ-LOI-25-11-art-7" and a.text_fr == "Nouvelle rédaction"
    assert a.replaced == "DZ-LOI-18-07-art-7" and a.role == "retrieved"


def test_two_seeds_amended_into_one_article_appear_once_with_both_clauses():
    newer = _art(9, law="DZ-LOI-25-11")
    rows = [_row("DZ-LOI-18-07-art-8", current=newer), _row("DZ-LOI-18-07-art-9", current=newer)]
    clauses = {"DZ-LOI-18-07-art-8": ["c2"], "DZ-LOI-18-07-art-9": ["c1"]}
    articles, _ = lr.apply_expansion({"DZ-LOI-18-07-art-8": 0.5, "DZ-LOI-18-07-art-9": 0.6}, rows, 10, clauses)
    assert [a.article_id for a in articles] == ["DZ-LOI-25-11-art-9"]
    assert articles[0].clause_ids == ["c1", "c2"]


def test_references_are_added_at_depth_one_after_retrieved_and_never_repealed():
    rows = [_row("DZ-LOI-18-07-art-75", refs=[_art(56), _art(12, repealed=True), _art(75)])]
    articles, _ = lr.apply_expansion({"DZ-LOI-18-07-art-75": 0.9}, rows, 10, {"DZ-LOI-18-07-art-75": ["c4"]})
    assert [(a.number, a.role) for a in articles] == [(75, "retrieved"), (56, "referenced")]
    # citing the referenced article is valid for the clause its citing article was retrieved for
    assert articles[1].clause_ids == ["c4"]


def test_a_reference_into_another_law_is_not_labelled_with_the_seed_law():
    rows = [_row("DZ-LOI-18-07-art-1", refs=[_art(3, law="DZ-ORD-75-58")])]
    articles, _ = lr.apply_expansion({"DZ-LOI-18-07-art-1": 0.9}, rows, 10)
    assert articles[1].law_id == "DZ-ORD-75-58" and articles[1].law_title is None


def test_a_referenced_article_that_was_also_retrieved_keeps_its_retrieved_role():
    rows = [_row("DZ-LOI-18-07-art-2", refs=[_art(1)]), _row("DZ-LOI-18-07-art-1")]
    articles, _ = lr.apply_expansion({"DZ-LOI-18-07-art-2": 0.9, "DZ-LOI-18-07-art-1": 0.4}, rows, 10)
    assert [(a.number, a.role) for a in articles] == [(2, "retrieved"), (1, "retrieved")]


def test_size_cap_keeps_the_best_retrieved_first():
    seeds = {f"DZ-LOI-18-07-art-{n}": n / 10 for n in range(1, 6)}
    rows = [_row(k, refs=[_art(50 + i)]) for i, k in enumerate(seeds)]
    articles, _ = lr.apply_expansion(seeds, rows, max_articles=3)
    assert [a.number for a in articles] == [5, 4, 3]


def test_seed_missing_from_the_graph_is_ignored():
    articles, dropped = lr.apply_expansion({"x": 0.9}, [{"seed": "x", "current": None}], 10)
    assert articles == [] and dropped == []


# ---- prompt block -----------------------------------------------------------

def test_prompt_block_labels_each_article_with_its_id_status_and_amendments():
    a = lr.LawArticleContext(
        article_id="DZ-LOI-18-07-art-44", law_id="DZ-LOI-18-07", number=44, text_fr="FR text", text_ar="نص",
        law_title="Loi 18-07", jo_ref="JO n°34", source_url=None, review_status="draft", score=1, role="referenced",
        amended_by=["DZ-LOI-25-11"],
    )
    block = lr.format_law_context(lr.LawContext(jurisdiction="DZ", articles=[a]))
    head, fr, ar = block.split("\n")
    assert head == ("[Law article_id=DZ-LOI-18-07-art-44 | Loi 18-07 | article 44 | JO n°34 | original text; "
                    "later amended by DZ-LOI-25-11 | text draft, not yet reviewed | cited by a retrieved article | nature unknown]")
    assert (fr, ar) == ("FR: FR text", "AR: نص")
    assert lr.format_law_context(lr.LawContext(jurisdiction="DZ")) is None
    a.reading_note = "six months, not ten"
    block = lr.format_law_context(lr.LawContext(jurisdiction="DZ", articles=[a]))
    assert block.endswith("HOW TO READ IT: six months, not ten")


# ---- resolve_law_context ----------------------------------------------------

class FakeQdrant:
    def __init__(self, collections=("law_articles_bge_m3",), count=5, fail=False):
        self.names, self.n, self.fail = collections, count, fail

    async def get_collections(self):
        if self.fail:
            raise ConnectionError("refused")
        return SimpleNamespace(collections=[SimpleNamespace(name=n) for n in self.names])

    async def count(self, collection, count_filter=None, exact=True):
        return SimpleNamespace(count=self.n)


class FakeDriver:
    def __init__(self, rows, fail=False):
        self.rows, self.fail, self.calls = rows, fail, []

    async def execute_query(self, query, params, database_=None):
        self.calls.append((query, params))
        if self.fail:
            raise RuntimeError("boom")
        if "UNWIND $ids" in query:
            return SimpleNamespace(records=[SimpleNamespace(data=lambda r=r: r) for r in self.rows])
        if "mandatory_elements_json" in query:
            return SimpleNamespace(records=[SimpleNamespace(data=lambda r=r: r) for r in CHECKLIST_ROWS])
        if "numeric_limits_json" in query:
            row = {"article_id": "DZ-LOI-18-07-art-35", "number": 35, "law_kind": "loi", "law_number": "18-07",
                   "limits": '[{"topic": "data.rectification_delay", "max": 10, "unit": "day", "quote": "dix (10) jours"}]'}
            return SimpleNamespace(records=[SimpleNamespace(data=lambda: row)])
        return SimpleNamespace(records=[{"law_id": "DZ-LOI-18-07", "amended_by": ["DZ-LOI-25-11"]}])


_ELEMENTS = [
    {"key": "processor_acts_on_instructions", "element": "Acts on instructions", "applies_when": "processing on behalf",
     "quote": "n’agit que sous la seule instruction", "categories": []},
    {"key": "only_for_employment", "element": "x", "applies_when": "y", "quote": "z z z z", "categories": ["Employment"]},
]
CHECKLIST_ROWS = [{
    "article": {"article_id": "DZ-LOI-18-07-art-39", "law_id": "DZ-LOI-18-07", "number": 39, "text_fr": "…", "nature": "imperative",
                "mandatory_elements_json": json.dumps(_ELEMENTS, ensure_ascii=False)},
    "law": {"law_id": "DZ-LOI-18-07", "title_fr": "Loi 18-07", "jo_ref": "JO n°34"},
}]


def _factory(driver):
    async def f():
        return driver
    return f


async def _down():
    raise LLMUnavailable("Neo4j unreachable")


CLAUSES = [SimpleNamespace(clause_id="c1", text="transfert à l'étranger"), SimpleNamespace(clause_id="c2", text=" ")]


@pytest.fixture
def stub_retrieve(monkeypatch):
    calls = []

    async def retrieve(client, collection, text, text_of, query_filter=None, top_k=None, **kw):
        calls.append((collection, text, query_filter, top_k))
        p = SimpleNamespace(payload={"article_id": "DZ-LOI-18-07-art-44", "text": "t"})
        return Retrieval(hits=[Hit(point=p, score=0.8)], candidates=1, hybrid=True, reranked=True)

    monkeypatch.setattr(lr.retrieval, "retrieve", retrieve)
    return calls


async def test_resolves_filters_by_jurisdiction_and_in_force_and_expands(stub_retrieve):
    driver = FakeDriver([_row("DZ-LOI-18-07-art-44")])
    ctx = await lr.resolve_law_context(CLAUSES, FakeQdrant(), _factory(driver))
    assert ctx.skipped is None and not ctx.failed
    assert ctx.article_ids == ["DZ-LOI-18-07-art-44"]
    assert ctx.articles[0].clause_ids == ["c1"] and ctx.articles[0].amended_by == ["DZ-LOI-25-11"]
    # one search per non-empty clause, on the law collection, scoped
    ((collection, text, flt, top_k),) = stub_retrieve
    assert (collection, text, top_k) == (settings.LAW_COLLECTION, "transfert à l'étranger", settings.LAW_TOP_K_PER_CLAUSE)
    assert {(c.key, c.match.value) for c in flt.must} == {("jurisdiction", "DZ"), ("in_force", True)}
    assert driver.calls[0][1] == {"jurisdiction": "DZ", "domains": None, "overriding_only": False}
    assert driver.calls[1][1] == {"ids": ["DZ-LOI-18-07-art-44"]}
    # the jurisdiction's numeric limits come along for the rule engine (FR-LAW-07)
    (limit,) = ctx.limits
    assert (limit.article_id, limit.topic, limit.max, limit.unit, limit.law_title) == (
        "DZ-LOI-18-07-art-35", "data.rectification_delay", 10, "day", "Loi 18-07")


async def test_the_checklist_of_the_contracts_domains_joins_the_context(stub_retrieve):
    driver = FakeDriver([_row("DZ-LOI-18-07-art-44")])
    ctx = await lr.resolve_law_context(CLAUSES, FakeQdrant(), _factory(driver), domains=["civil", "data"], category="Commercial")
    (el,) = ctx.checklist  # the Employment-only element is left out of a Commercial contract
    assert (el.key, el.article_id) == ("processor_acts_on_instructions", "DZ-LOI-18-07-art-39")
    assert ctx.article_ids == ["DZ-LOI-18-07-art-44", "DZ-LOI-18-07-art-39"]
    art = ctx.articles[1]
    assert (art.role, art.nature, art.clause_ids, art.law_title) == ("checklist", "imperative", [], "Loi 18-07")
    (query, params), = [c for c in driver.calls if "mandatory_elements_json" in c[0]]
    assert params == {"jurisdiction": "DZ", "domains": ["civil", "data"], "overriding_only": False}
    ctx = await lr.resolve_law_context(CLAUSES, FakeQdrant(), _factory(driver), domains=["civil", "labor"], category="Employment")
    assert [e.key for e in ctx.checklist] == ["processor_acts_on_instructions", "only_for_employment"]


async def test_no_domains_means_no_checklist_query(stub_retrieve):
    driver = FakeDriver([_row("DZ-LOI-18-07-art-44")])
    ctx = await lr.resolve_law_context(CLAUSES, FakeQdrant(), _factory(driver))
    assert ctx.checklist == [] and not any("mandatory_elements_json" in q for q, _ in driver.calls)


def test_a_malformed_checklist_row_is_skipped():
    rows = [{"article": {"article_id": "a", "mandatory_elements_json": "{not json"}},
            {"article": {"article_id": "b", "mandatory_elements_json": '[{"key": "k", "element": "e", "applies_when": "w"}]'}}]
    assert lr.checklist_from_rows(rows, None) == ([], [])


async def test_no_law_imported_is_skipped_not_failed(stub_retrieve):
    for qdrant in (FakeQdrant(collections=()), FakeQdrant(count=0)):
        ctx = await lr.resolve_law_context(CLAUSES, qdrant, _factory(FakeDriver([])))
        assert ctx.articles == [] and not ctx.failed and "no DZ law is imported" in ctx.skipped
    assert stub_retrieve == []


async def test_disabled_is_skipped(monkeypatch, stub_retrieve):
    monkeypatch.setattr(settings, "LAW_RETRIEVAL_ENABLED", False)
    ctx = await lr.resolve_law_context(CLAUSES, FakeQdrant(), _factory(FakeDriver([])))
    assert "disabled" in ctx.skipped and not ctx.failed


async def test_unreachable_qdrant_raises_a_typed_error(stub_retrieve):
    with pytest.raises(LLMUnavailable):
        await lr.resolve_law_context(CLAUSES, FakeQdrant(fail=True), _factory(FakeDriver([])))


async def test_graph_down_or_failing_is_a_failed_check_and_no_ungraphed_articles(stub_retrieve):
    ctx = await lr.resolve_law_context(CLAUSES, FakeQdrant(), _down)
    assert ctx.failed and "law graph is unavailable" in ctx.skipped and ctx.articles == []
    ctx = await lr.resolve_law_context(CLAUSES, FakeQdrant(), _factory(FakeDriver([], fail=True)))
    assert ctx.failed and "RuntimeError" in ctx.skipped and ctx.articles == []


# ---- findings ---------------------------------------------------------------

def test_finding_rows_link_only_articles_that_were_provided():
    from app.services.compliance_check import ComplianceFinding, LawReference

    f = ComplianceFinding(
        finding_id="COMP-001", finding_type="legal_risk", domain="data_privacy", severity="high", impact="significant",
        confidence_score=0.8, title="Transfer abroad", description="d", affected_clauses=[], source="compliance_agent",
        law_references=[LawReference(article_id="DZ-LOI-18-07-art-44", quote="ne peut"),
                        LawReference(article_id="DZ-LOI-99-99-art-1")],
    )
    rows, dropped = lr.finding_rows([f], ["DZ-LOI-18-07-art-44"])
    assert dropped == 1
    assert rows == [{"finding_id": "COMP-001", "title": "Transfer abroad", "severity": "high", "domain": "data_privacy",
                     "cites": [{"article_id": "DZ-LOI-18-07-art-44", "quote": "ne peut"}]}]


async def test_record_findings_is_org_scoped_and_best_effort():
    ctx = lr.LawContext(jurisdiction="DZ")
    driver = FakeDriver([])
    assert await lr.record_findings("org-1", "c1", [], ctx, _factory(driver))
    params = driver.calls[0][1]
    assert (params["org_id"], params["contract_id"], params["findings"]) == ("org-1", "c1", [])
    assert "{org_id: $org_id, contract_id: $contract_id}" in driver.calls[0][0]
    assert await lr.record_findings(None, "c1", [], ctx, _factory(driver)) is False  # no org: nothing written
    assert await lr.record_findings("org-1", "c1", [], ctx, _down) is False  # graph down: logged, not raised


def test_law_is_searched_only_in_the_contracts_law_domains():
    flt = lr._law_filter("DZ", ["civil", "data"])
    keys = {c.key: c.match for c in flt.must}
    assert keys["jurisdiction"].value == "DZ" and keys["in_force"].value is True
    # A data-hosting contract is not read against procurement or labour law.
    assert keys["domains"].any == ["civil", "data"]
    assert "domains" not in {c.key for c in lr._law_filter("DZ").must}


def test_an_article_context_shows_its_bis_number_and_the_wording_it_carries():
    ctx = lr._context_from_props(
        {"article_id": "DZ-LOI-18-07-art-41-bis", "law_id": "DZ-LOI-18-07", "number": 41,
         "label": "41 bis", "wording_of": "DZ-LOI-25-11", "text_fr": "Le responsable du traitement …"},
        {"law_id": "DZ-LOI-18-07", "title_fr": "Loi 18-07", "jo_ref": "JO n°34"}, 0.9, "retrieved",
    )
    assert ctx.display_number == "41 bis"
    block = lr.format_law_context(lr.LawContext(jurisdiction="DZ", articles=[ctx]))
    assert "article 41 bis" in block and "as amended by DZ-LOI-25-11" in block


# ---- FR-LAW-09/16 coverage (#19) ---------------------------------------------

def _jur(gov=None, parties=(), place=None, status="done", stale=False, gov_status="found"):
    def fact(v, s="found"):
        return {"value": v, "status": s} if v is not None else {"value": None, "status": "absent"}
    return {
        "status": status, "stale": stale,
        "values": {
            "governing_law": fact(gov, gov_status),
            "parties": {"value": [{"name": n, "country": c} for n, c in parties], "status": "found"} if parties else {"status": "absent"},
            "place_of_performance": fact(place),
        },
    }


def test_coverage_algerian_governing_law_is_covered():
    assert lr.decide_coverage(_jur("DZ"), "DZ").kind == "covered"


def test_coverage_foreign_law_with_an_algerian_party_is_partial():
    c = lr.decide_coverage(_jur("FR", parties=[("Batimed", "DZ"), ("Vinci", "FR")]), "DZ")
    assert (c.kind, c.not_covered_law) == ("partial", "FR")
    assert "overriding" in c.reason and "FR law" in c.reason


def test_coverage_foreign_law_performed_in_algeria_is_partial():
    assert lr.decide_coverage(_jur("DE", place="DZ"), "DZ").kind == "partial"


def test_coverage_foreign_law_without_connection_is_not_covered():
    c = lr.decide_coverage(_jur("FR", parties=[("A", "FR"), ("B", "DE")], place="FR"), "DZ")
    assert (c.kind, c.not_covered_law) == ("not_covered", "FR")


@pytest.mark.parametrize("record", [
    None,
    {"status": "failed", "error": "down"},
    _jur(None),
    _jur("FR", gov_status="unclear"),
    _jur("DZ", stale=True),
])
def test_coverage_missing_unclear_or_stale_is_never_covered(record):
    c = lr.decide_coverage(record, "DZ")
    assert c.kind == "assumed" and c.reason


async def test_not_covered_skips_the_law_with_the_reason(stub_retrieve):
    driver = FakeDriver([_row("DZ-LOI-18-07-art-44")])
    cov = lr.Coverage("not_covered", "FR", "FR law governs the contract and is not covered by the law library")
    ctx = await lr.resolve_law_context(CLAUSES, FakeQdrant(), _factory(driver), coverage=cov)
    assert ctx.skipped.startswith("not covered by the law library") and not ctx.failed
    assert ctx.coverage == "not_covered" and stub_retrieve == [] and driver.calls == []


async def test_partial_retrieves_and_keeps_only_overriding_articles(stub_retrieve):
    overriding = _art(44, overriding=True)
    ordinary_ref = _art(45)
    driver = FakeDriver([_row("DZ-LOI-18-07-art-44", current=overriding, refs=[ordinary_ref])])
    cov = lr.Coverage("partial", "FR", "checked against DZ overriding rules only; FR law (governing law) is not covered")
    ctx = await lr.resolve_law_context(CLAUSES, FakeQdrant(), _factory(driver), coverage=cov)
    assert ctx.coverage == "partial" and ctx.not_covered_law == "FR" and ctx.skipped is None
    ((_, _, flt, _),) = stub_retrieve
    assert ("overriding", True) in {(c.key, c.match.value) for c in flt.must}
    assert ctx.article_ids == ["DZ-LOI-18-07-art-44"]  # the ordinary referenced article is left out
    assert driver.calls[0][1]["overriding_only"] is True


async def test_partial_without_any_overriding_article_is_skipped(stub_retrieve):
    class NoOverriding(FakeQdrant):
        async def count(self, collection, count_filter=None, exact=True):
            keys = {c.key for c in count_filter.must}
            return SimpleNamespace(count=0 if "overriding" in keys else 5)

    cov = lr.Coverage("partial", "FR", "checked against DZ overriding rules only; FR law (governing law) is not covered")
    ctx = await lr.resolve_law_context(CLAUSES, NoOverriding(), _factory(FakeDriver([])), coverage=cov)
    assert "no DZ article is marked overriding yet" in ctx.skipped and not ctx.failed

"""services/law_library.py (#24, FR-LAW-04): the source-file schema, article
references, and an idempotent import into Neo4j + Qdrant. The embedder,
Neo4j driver and Qdrant are stubbed; no legal text is generated or judged."""
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.config import settings
from app.exceptions import LLMUnavailable
from app.services import law_library as lib
from app.services.embedding_client import SparseVector

URL_FR = "https://www.joradp.dz/FTP/jo-francais/2018/F2018034.pdf"
URL_AR = "https://www.joradp.dz/FTP/jo-arabe/2018/A2018034.pdf"


def _law(**overrides):
    data = {
        "law_id": "DZ-18-07", "domain": "data", "kind": "loi", "number": "18-07",
        "title_fr": "Loi relative à la protection des personnes physiques",
        "title_ar": "قانون يتعلق بحماية الأشخاص الطبيعيين",
        "signature_date": "2018-06-10", "jo_ref": "JO n°34 du 10 juin 2018",
        "source_url_fr": URL_FR, "source_url_ar": URL_AR, "corpus_text_id": "098850",
        "relations": [{"kind": "amended_by", "law_id": "DZ-25-11", "title": "Loi 25-11", "date": "2025-07-24"}],
        "review": {"status": "machine_verified"},
        "articles": [
            {"number": 1, "text_fr": "La présente loi a pour objet …", "text_ar": "يهدف هذا القانون …", "page_fr": 10, "page_ar": 12},
            {"number": 2, "text_fr": "Conformément à l'article 1er …", "refers_to": [1], "topics": ["data.consent"]},
        ],
    }
    data.update(overrides)
    return lib.LawSource.model_validate(data)


# --- schema ------------------------------------------------------------------------

def test_a_valid_law_parses():
    law = _law()
    assert law.articles[1].refers_to == [1] and law.review.status == "machine_verified"


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"source_url_ar": None}, "source_url_ar is missing"),
        ({"law_id": "18-07"}, "must look like DZ-18-07"),
        ({"articles": [{"number": 1, "text_fr": "a"}, {"number": 1, "text_fr": "b"}]}, "duplicate article numbers [1]"),
        ({"articles": [{"number": 1}]}, "has no text"),
        ({"articles": [{"number": 1, "text_fr": "a", "refers_to": [9]}]}, "unknown articles [9]"),
        ({"review": {"status": "reviewed"}}, "needs review.reviewed_by"),
        ({"articles": [{"number": 1, "text_fr": "dans un délai de dix (10) jours", "numeric_limits": [
            {"topic": "data.rectification_delay", "max": 10, "unit": "day", "quote": "dans un délai de trente jours"}]}]},
         "numeric limit quote is not in the article text"),
        ({"articles": [{"number": 1, "text_fr": "dix (10) jours", "numeric_limits": [
            {"topic": "t", "unit": "day", "quote": "dix (10) jours"}]}]}, "needs max or min"),
    ],
)
def test_invalid_sources_are_rejected(overrides, message):
    with pytest.raises(ValidationError) as e:
        _law(**overrides)
    assert message in str(e.value)


def test_numeric_limits_must_quote_the_article_and_travel_to_the_graph_as_json():
    import json

    text = "Le responsable procède aux rectifications\n dans un délai de dix (10) jours de sa saisine."
    law = _law(articles=[{"number": 1, "text_fr": text, "numeric_limits": [
        {"topic": "data.rectification_delay", "max": 10, "unit": "day",
         "quote": "dans un délai de dix (10) jours de sa saisine"}]}])  # line break in the text is fine
    (art,) = dict(lib.graph_statements(law)[2:3])[lib._Q_ARTICLES]["articles"]
    assert json.loads(art["props"]["numeric_limits_json"]) == [{
        "topic": "data.rectification_delay", "max": 10.0, "min": None, "unit": "day",
        "quote": "dans un délai de dix (10) jours de sa saisine", "exceptions": []}]
    assert dict(lib.graph_statements(_law())[2:3])[lib._Q_ARTICLES]["articles"][0]["props"]["numeric_limits_json"] is None


_EL = {"key": "processor_acts_on_instructions", "element": "The processor acts only on instructions",
       "applies_when": "processing on behalf of the other party", "quote": "n’agit que sous la seule instruction"}


@pytest.mark.parametrize("articles, message", [
    ([{"number": 1, "text_fr": "Le sous-traitant n'agit que sur ordre.", "mandatory_elements": [_EL]}],
     "mandatory element 'processor_acts_on_instructions' quote is not in the article text"),
    ([{"number": 1, "text_fr": "il n’agit que sous la seule instruction du responsable", "mandatory_elements": [_EL]},
      {"number": 2, "text_fr": "il n’agit que sous la seule instruction du responsable", "mandatory_elements": [_EL]}],
     "duplicate mandatory element keys ['processor_acts_on_instructions']"),
    ([{"number": 1, "text_fr": "il n’agit que sous la seule instruction", "mandatory_elements": [{**_EL, "categories": ["Leasing"]}]}],
     "unknown contract categories ['Leasing']"),
    ([{"number": 1, "text_fr": "a", "nature": "dispositive"}], "Input should be 'imperative' or 'suppletive'"),
    ([{"number": 1, "text_fr": "il n’agit que sous la seule instruction", "text_ar": "لا يتصرف إلا بناء على تعليمات",
       "mandatory_elements": [{**_EL, "quote_ar": "يتصرف كما يشاء"}]}],
     "mandatory element 'processor_acts_on_instructions' quote_ar is not in the Arabic text"),
])
def test_invalid_natures_and_mandatory_elements_are_rejected(articles, message):
    with pytest.raises(ValidationError) as e:
        _law(articles=articles)
    assert message in str(e.value)


def test_nature_and_mandatory_elements_travel_to_the_graph_and_the_payload(embedder):
    import json

    law = _law(default_nature="imperative", articles=[
        {"number": 1, "text_fr": "le sous-traitant n’agit que sous la seule instruction du responsable",
         "mandatory_elements": [{**_EL, "categories": ["Commercial"]}]},
        {"number": 2, "text_fr": "Sauf convention contraire, le prix est payable comptant.", "nature": "suppletive"},
    ])
    one, two = dict(lib.graph_statements(law)[2:3])[lib._Q_ARTICLES]["articles"]
    assert (one["props"]["nature"], two["props"]["nature"]) == ("imperative", "suppletive")
    assert json.loads(one["props"]["mandatory_elements_json"]) == [{**_EL, "categories": ["Commercial"], "element_ar": None, "quote_ar": None}]
    assert two["props"]["mandatory_elements_json"] is None
    assert [p.payload["nature"] for p in lib.passages(law)] == ["imperative", "suppletive"]
    assert dict(lib.graph_statements(_law())[2:3])[lib._Q_ARTICLES]["articles"][0]["props"]["nature"] is None


def test_the_seeded_loi_18_07_is_imperative_and_lists_the_processor_contract_elements():
    from pathlib import Path

    law = lib.load_law_file(Path(lib.__file__).parents[1] / "law_corpus" / "dz" / "loi-18-07.yaml")
    assert law.default_nature == "imperative"
    (art,) = [a for a in law.articles if a.mandatory_elements]
    assert art.number == 39
    assert [el.key for el in art.mandatory_elements] == ["processor_acts_on_instructions", "processor_security_obligations"]
    assert all(el.element_ar for el in art.mandatory_elements)
    assert art.mandatory_elements[1].quote_ar == "وعلى تقيده بالالتزامات المنصوص عليها في المادة 38"


def test_the_seeded_loi_18_07_carries_its_rectification_limit():
    from pathlib import Path

    law = lib.load_law_file(Path(lib.__file__).parents[1] / "law_corpus" / "dz" / "loi-18-07.yaml")
    (limit,) = [lim for a in law.articles for lim in a.numeric_limits]
    assert (limit.topic, limit.max, limit.unit) == ("data.rectification_delay", 10, "day")


def test_load_law_file_reads_yaml(tmp_path):
    path = tmp_path / "18-07.yaml"
    path.write_text(
        "law_id: DZ-18-07\ndomain: data\nkind: loi\nnumber: '18-07'\njo_ref: JO n°34\nsource_url_ar: " + URL_AR + "\n"
        "articles:\n  - number: 1\n    text_ar: |\n      يهدف هذا القانون إلى تحديد قواعد\n      حماية الأشخاص.\n",
        encoding="utf-8",
    )
    law = lib.load_law_file(path)
    assert law.articles[0].text_ar == "يهدف هذا القانون إلى تحديد قواعد\nحماية الأشخاص.\n"


# --- ids, links, references ----------------------------------------------------------

def test_ids_are_stable_and_distinct_per_language_and_version():
    assert lib.article_id("DZ-18-07", 7) == "DZ-18-07-art-7"
    assert lib.point_id("DZ-18-07", 7, "fr") == lib.point_id("DZ-18-07", 7, "fr")
    assert len({lib.point_id("DZ-18-07", 7, "fr"), lib.point_id("DZ-18-07", 7, "ar"), lib.point_id("DZ-18-07", 7, "fr", 2)}) == 3


def test_source_link_points_at_the_pdf_page():
    assert lib.source_link(URL_FR, 10) == URL_FR + "#page=10"
    assert lib.source_link(URL_FR, None) == URL_FR and lib.source_link(None, 3) is None


@pytest.mark.parametrize(
    "text, lang, expected",
    [
        ("en méconnaissance des dispositions de l’article 43 de la présente loi", "fr", [43]),
        ("prévues aux articles 12, 14 et 16 de la présente loi, et à l'article 7 du code pénal", "fr", [12, 14, 16]),
        ("visée à l'article 5 ci-dessus de la présente loi", "fr", [5]),
        ("تحت طائلة العقوبات المنصوص عليها في المادة 56 من هذا القانون", "ar", [56]),
        ("طبقا للمادّة 43 من هذا القانون", "ar", [43]),
        ("conformément à l'article 3 de la présente loi", "fr", []),  # its own number is dropped
    ],
)
def test_extract_refs(text, lang, expected):
    assert lib.extract_refs(text, lang, own_number=3) == expected


# --- import ------------------------------------------------------------------------

class FakeTx:
    def __init__(self, log):
        self.log = log

    async def run(self, query, params):
        self.log.append((query, params))


class FakeSession:
    def __init__(self, graph):
        self.graph = graph

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def execute_write(self, fn):
        if self.graph.fail:
            raise ConnectionError("neo4j down")
        tx_log = []
        await fn(FakeTx(tx_log))
        self.graph.transactions.append(tx_log)


class FakeGraph:
    def __init__(self, fail=False):
        self.fail = fail
        self.transactions = []
        self.database = None

    def session(self, database=None):
        self.database = database
        return FakeSession(self)


class FakeQdrant:
    def __init__(self):
        self.collections = []
        self.calls = []

    async def get_collections(self):
        return SimpleNamespace(collections=[SimpleNamespace(name=n) for n in self.collections])

    async def create_collection(self, **kwargs):
        self.collections.append(kwargs["collection_name"])
        self.calls.append(("create_collection", kwargs))

    async def create_payload_index(self, **kwargs):
        self.calls.append(("create_payload_index", kwargs))

    async def delete(self, **kwargs):
        self.calls.append(("delete", kwargs))

    async def upsert(self, **kwargs):
        self.calls.append(("upsert", kwargs))


@pytest.fixture
def embedder(monkeypatch):
    state = {"dense_error": None, "sparse": True}

    async def dense(texts):
        if state["dense_error"]:
            raise state["dense_error"]
        return [[0.1, 0.2] for _ in texts]

    async def sparse(texts):
        return [SparseVector(indices=[3], values=[0.5]) for _ in texts] if state["sparse"] else None

    monkeypatch.setattr(lib.embedding_client, "embed_dense", dense)
    monkeypatch.setattr(lib.embedding_client, "embed_sparse", sparse)
    return state


def _upserted(qdrant):
    return [p for name, kw in qdrant.calls if name == "upsert" for p in kw["points"]]


async def test_import_writes_graph_then_replaces_qdrant_points(embedder):
    law, graph, qdrant = _law(), FakeGraph(), FakeQdrant()
    report = await lib.import_law(law, qdrant, graph, collection="law_test")

    assert graph.database == settings.NEO4J_DATABASE
    [tx] = graph.transactions
    queries = [q for q, _ in tx]
    assert "MERGE (l:Law {law_id: $law_id})" in queries[0]
    assert "DETACH DELETE a" in queries[1]  # articles the file no longer has
    articles = tx[2][1]["articles"]
    assert [a["article_id"] for a in articles] == ["DZ-18-07-art-1", "DZ-18-07-art-2"]
    assert articles[0]["props"]["source_url_fr"] == URL_FR + "#page=10"
    assert articles[0]["props"]["review_status"] == "machine_verified"
    assert tx[4][1]["refs"] == [{"src": "DZ-18-07-art-2", "dst": "DZ-18-07-art-1"}]
    assert tx[5][1]["topics"] == [{"article_id": "DZ-18-07-art-2", "key": "data.consent"}]
    assert "AMENDED_BY" in queries[-1] and tx[-1][1]["related"][0]["law_id"] == "DZ-25-11"

    names = [n for n, _ in qdrant.calls]
    assert names.index("delete") < names.index("upsert")  # replace, not append
    delete = next(kw for n, kw in qdrant.calls if n == "delete")
    assert delete["points_selector"].filter.must[0].match.value == "DZ-18-07"
    points = _upserted(qdrant)
    assert len(points) == 3  # art 1 fr + ar, art 2 fr
    fr1 = next(p for p in points if p.payload["number"] == 1 and p.payload["lang"] == "fr")
    assert fr1.id == lib.point_id("DZ-18-07", 1, "fr")
    assert fr1.payload["amended_by"] == ["DZ-25-11"] and fr1.payload["consolidated"] is False
    assert fr1.payload["in_force"] is True and fr1.payload["has_sparse"] is True
    assert (report.articles, report.points, report.references, report.dense_only) == (2, 3, 1, 0)


async def test_reimport_produces_the_same_ids(embedder):
    law, q1, q2 = _law(), FakeQdrant(), FakeQdrant()
    await lib.import_law(law, q1, FakeGraph(), collection="law_test")
    await lib.import_law(law, q2, FakeGraph(), collection="law_test")
    assert sorted(p.id for p in _upserted(q1)) == sorted(p.id for p in _upserted(q2))


async def test_embedder_down_writes_nothing(embedder):
    embedder["dense_error"] = LLMUnavailable("brev down")
    graph, qdrant = FakeGraph(), FakeQdrant()
    with pytest.raises(LLMUnavailable):
        await lib.import_law(_law(), qdrant, graph, collection="law_test")
    assert graph.transactions == [] and qdrant.calls == []


async def test_neo4j_failure_is_typed_and_qdrant_untouched(embedder):
    qdrant = FakeQdrant()
    with pytest.raises(LLMUnavailable):
        await lib.import_law(_law(), qdrant, FakeGraph(fail=True), collection="law_test")
    assert qdrant.calls == []


async def test_no_sparse_head_imports_dense_only(embedder):
    embedder["sparse"] = False
    qdrant = FakeQdrant()
    report = await lib.import_law(_law(), qdrant, FakeGraph(), collection="law_test")
    assert report.dense_only == 3 and all(set(p.vector) == {"dense"} for p in _upserted(qdrant))


async def test_repealed_law_marks_articles_not_in_force(embedder):
    law = _law(relations=[{"kind": "repealed_by", "law_id": "DZ-30-01"}])
    qdrant, graph = FakeQdrant(), FakeGraph()
    await lib.import_law(law, qdrant, graph, collection="law_test")
    assert all(p.payload["in_force"] is False for p in _upserted(qdrant))
    assert all(a["props"]["in_force"] is False for a in graph.transactions[0][2][1]["articles"])
    assert "REPEALED_BY" in graph.transactions[0][-1][0]


async def test_collection_is_created_once_with_dense_sparse_and_indexes(embedder):
    qdrant = FakeQdrant()
    await lib.import_law(_law(), qdrant, FakeGraph(), collection="law_test")
    await lib.import_law(_law(), qdrant, FakeGraph(), collection="law_test")
    creates = [kw for n, kw in qdrant.calls if n == "create_collection"]
    assert len(creates) == 1
    assert creates[0]["vectors_config"]["dense"].size == settings.EMBED_DIM and "sparse" in creates[0]["sparse_vectors_config"]
    indexed = {kw["field_name"] for n, kw in qdrant.calls if n == "create_payload_index"}
    assert indexed == {"law_id", "article_id", "jurisdiction", "lang", "in_force", "topics", "domains", "overriding"}


# --- amendments folded in, repealed and inserted articles (FR-LAW-05) ----------------

URL_25_11 = "https://www.joradp.dz/FTP/jo-francais/2025/F2025048.pdf"


def _amended_law(**overrides):
    articles = [
        {"number": 1, "text_fr": "La présente loi a pour objet …"},
        {"number": 10, "text_fr": "Les données relatives aux infractions …", "repealed_by": "DZ-25-11"},
        {"number": 41, "text_fr": "Toute personne agissant sous l’autorité …"},
        {"number": 41, "suffix": "bis", "text_fr": "Le responsable du traitement … désignent … un délégué",
         "amended_by": "DZ-25-11", "source_url_fr": URL_25_11, "page_fr": 15},
    ]
    return _law(articles=articles, amendments_applied=["DZ-25-11"], **overrides)


def test_an_inserted_bis_article_gets_its_own_id_label_and_jo_issue():
    law = _amended_law()
    bis = law.articles[3]
    assert bis.label == "41 bis" and law.articles[2].label == "41"
    assert lib.article_id(law.law_id, bis.number, bis.suffix) == "DZ-18-07-art-41-bis"
    assert lib.article_id(law.law_id, 41, "bis 1") == "DZ-18-07-art-41-bis-1"
    p = next(x for x in lib.passages(law) if x.article_id == "DZ-18-07-art-41-bis")
    assert p.payload["label"] == "41 bis" and p.payload["wording_of"] == "DZ-25-11"
    # The wording was published in the 2025 JO, not in the 2018 issue of the law.
    assert p.payload["source_url"] == f"{URL_25_11}#page=15"
    assert p.point_id != next(x for x in lib.passages(law) if x.article_id == "DZ-18-07-art-41").point_id
    # its Arabic wording isn't imported: no link to the law's 2018 Arabic issue
    assert lib.article_source(law, bis, "ar") is None
    assert lib.article_source(law, law.articles[0], "ar") == URL_AR


def test_a_repealed_article_is_kept_out_of_force_while_the_law_stays_in_force():
    law = _amended_law()
    payload = {p.article_id: p.payload for p in lib.passages(law)}
    assert payload["DZ-18-07-art-10"]["in_force"] is False
    assert payload["DZ-18-07-art-1"]["in_force"] is True
    stmts = lib.graph_statements(law)
    repeals = next(params for q, params in stmts if "MERGE (a)-[:REPEALED_BY]->(o)" in q)
    assert repeals["repeals"] == [{"article_id": "DZ-18-07-art-10", "law_id": "DZ-25-11"}]
    props = next(params for q, params in stmts if "SET a += art.props" in q)
    by_id = {a["article_id"]: a["props"] for a in props["articles"]}
    assert by_id["DZ-18-07-art-10"]["in_force"] is False and by_id["DZ-18-07-art-41-bis"]["label"] == "41 bis"


def test_an_applied_amendment_is_no_longer_pending():
    assert lib.pending_amendments(_law()) == ["DZ-25-11"]
    law = _amended_law()
    assert lib.pending_amendments(law) == []
    assert all(p.payload["amended_by"] == [] for p in lib.passages(law))
    law_props = lib.graph_statements(law)[0][1]["props"]
    assert law_props["amendments_applied"] == ["DZ-25-11"]


@pytest.mark.parametrize(
    "articles, applied, message",
    [
        ([{"number": 1, "text_fr": "…", "amended_by": "DZ-25-11"}], [], "not in amendments_applied"),
        ([{"number": 1, "text_fr": "…", "repealed_by": "DZ-99-99"}], [], "not a relation of the law"),
        ([{"number": 1, "text_fr": "…"}], ["DZ-99-99"], "are not amended_by relations"),
        ([{"number": 41, "text_fr": "…"}, {"number": 41, "suffix": "bis", "text_fr": "…"},
          {"number": 41, "suffix": "bis", "text_fr": "…"}], [], "duplicate article numbers"),
        ([{"number": 41, "suffix": "bis2", "text_fr": "…"}], [], "suffix"),
    ],
)
def test_amendment_bookkeeping_is_checked(articles, applied, message):
    with pytest.raises(ValidationError, match=message):
        _law(articles=articles, amendments_applied=applied)


def test_the_repo_law_files_say_which_amendments_they_lack():
    from pathlib import Path
    files = {p.name: lib.load_law_file(p) for p in Path("app/law_corpus/dz").glob("*.yaml")}
    data = files["loi-18-07.yaml"]
    assert lib.pending_amendments(data) == []  # Loi 25-11 folded in
    assert {a.label for a in data.articles if a.repealed_by} == {"10", "11"}
    assert {"41 bis", "41 bis 1", "41 bis 2", "41 bis 3"} <= {a.label for a in data.articles}
    assert "DZ-LOI-22-16" in lib.pending_amendments(files["loi-90-11.yaml"])


def test_overriding_needs_the_reviewers_justification():
    # FR-LAW-16 (#19): the flag is the reviewer's call, with the reason.
    with pytest.raises(ValidationError) as e:
        _law(articles=[{"number": 1, "text_fr": "Disposition d'ordre public.", "overriding": True}])
    assert "overriding: true needs the reviewer's overriding_justification" in str(e.value)
    with pytest.raises(ValidationError):
        _law(articles=[{"number": 1, "text_fr": "a", "overriding": True, "overriding_justification": "  "}])


def test_overriding_travels_to_the_graph_and_the_payload(embedder):
    law = _law(articles=[
        {"number": 1, "text_fr": "Disposition d'ordre public international.", "overriding": True,
         "overriding_justification": "Loi de police: s'applique à tout employeur établi en Algérie."},
        {"number": 2, "text_fr": "Sauf convention contraire, le prix est payable comptant."},
    ])
    one, two = dict(lib.graph_statements(law)[2:3])[lib._Q_ARTICLES]["articles"]
    assert (one["props"]["overriding"], two["props"]["overriding"]) == (True, False)
    assert [p.payload["overriding"] for p in lib.passages(law)] == [True, False]


def test_the_trial_period_limit_and_its_reading_note_reach_graph_and_search():
    """Loi 90-11 art. 18: the French JO prints ten months, the Arabic six."""
    from pathlib import Path
    law = lib.load_law_file(Path("app/law_corpus/dz/loi-90-11.yaml"))
    art = next(a for a in law.articles if a.number == 18)
    [limit] = art.numeric_limits
    assert (limit.max, limit.unit) == (6, "month") and limit.quote in art.text_ar
    assert "dix (10) mois" in art.text_fr  # kept as printed
    points = [p.payload for p in lib.passages(law) if p.number == 18]
    assert {p["lang"] for p in points} == {"fr", "ar"}
    assert {p["reading_note"] for p in points} == {art.reading_note}
    props = next(r["props"] for _, params in lib.graph_statements(law) for r in params.get("articles", [])
                 if r["article_id"] == "DZ-LOI-90-11-art-18")
    assert props["reading_note"] == art.reading_note

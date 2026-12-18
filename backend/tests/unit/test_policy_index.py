"""services/embedding.py's policy index (FR-LAW-01): stable point ids,
replace-not-duplicate writes, dense-only fallback, typed failures. Qdrant and
the embedder are stubbed — no vectors are produced or judged."""
from types import SimpleNamespace

import pytest
from beanie import PydanticObjectId

from app.config import settings
from app.exceptions import LLMTimeout, LLMUnavailable
from app.models.policy import Clause, PoStatus, Template
from app.services import embedding as emb
from app.services.embedding_client import SparseVector


class FakeQdrant:
    def __init__(self, collections=(), fail_on=None):
        self.calls = []
        self.collections = list(collections)
        self.fail_on = fail_on
        self.points = []

    def _call(self, name, **kwargs):
        self.calls.append((name, kwargs))
        if name == self.fail_on:
            raise ConnectionError("qdrant down")

    async def get_collections(self):
        return SimpleNamespace(collections=[SimpleNamespace(name=n) for n in self.collections])

    async def create_collection(self, **kwargs):
        self._call("create_collection", **kwargs)

    async def create_payload_index(self, **kwargs):
        self._call("create_payload_index", **kwargs)

    async def delete(self, **kwargs):
        self._call("delete", **kwargs)

    async def upsert(self, **kwargs):
        self._call("upsert", **kwargs)

    async def query_points(self, **kwargs):
        self._call("query_points", **kwargs)
        return SimpleNamespace(points=self.points)


def _template(*clause_ids):
    return Template.model_construct(
        id=PydanticObjectId(),
        name="Labour baseline",
        country="Algeria",
        policy_type="Employment",
        version=3,
        status=PoStatus.ACTIVE,
        clauses=[Clause(clause_id=c, title=f"T{c}", text=f"text {c}") for c in clause_ids],
    )


@pytest.fixture
def qdrant(monkeypatch):
    client = FakeQdrant()
    monkeypatch.setattr(emb.TextDocumentProcessor, "qdrant", client)
    monkeypatch.setattr(emb.TextDocumentProcessor, "collection_name", "policies_test")
    return client


@pytest.fixture
def embedder(monkeypatch):
    state = {"sparse": "ok", "dense_error": None}

    async def dense(texts):
        if state["dense_error"]:
            raise state["dense_error"]
        return [[0.1, 0.2, 0.3] for _ in texts]

    async def sparse(texts):
        if state["sparse"] == "down":
            raise LLMUnavailable("brev down")
        if state["sparse"] == "none":
            return None
        return [SparseVector(indices=[5, 9], values=[0.4, 0.2]) for _ in texts]

    async def rerank(query, documents, top_n=None):
        if state.get("rerank") is None:
            raise LLMUnavailable("no reranker")
        state["rerank_docs"] = documents
        return state["rerank"]

    monkeypatch.setattr(emb.embedding_client, "embed_dense", dense)
    monkeypatch.setattr(emb.embedding_client, "embed_sparse", sparse)
    monkeypatch.setattr(emb.embedding_client, "rerank", rerank)
    return state


def test_point_id_is_stable_and_unique_per_template_clause():
    a = emb.clause_point_id("t1", "c1")
    assert a == emb.clause_point_id("t1", "c1")
    assert a != emb.clause_point_id("t1", "c2")
    assert a != emb.clause_point_id("t2", "c1")


async def test_embed_template_replaces_old_points_with_dense_and_sparse(qdrant, embedder):
    template = _template("1", "2")
    await emb.TextDocumentProcessor.embed_template(template)

    assert [name for name, _ in qdrant.calls] == ["delete", "upsert"]
    delete_filter = qdrant.calls[0][1]["points_selector"].filter
    assert delete_filter.must[0].key == "template_id"
    assert delete_filter.must[0].match.value == str(template.id)

    points = qdrant.calls[1][1]["points"]
    assert [p.id for p in points] == [emb.clause_point_id(str(template.id), c) for c in ("1", "2")]
    assert set(points[0].vector) == {"dense", "sparse"}
    assert points[0].vector["sparse"].indices == [5, 9]
    assert points[0].payload["has_sparse"] is True
    assert points[0].payload["clause_id"] == "1"
    assert points[0].payload["embed_model"] == settings.EMBED_MODEL


async def test_reembedding_the_same_template_writes_the_same_ids(qdrant, embedder):
    template = _template("1")
    await emb.TextDocumentProcessor.embed_template(template)
    await emb.TextDocumentProcessor.embed_template(template)
    upserts = [kw["points"][0].id for name, kw in qdrant.calls if name == "upsert"]
    assert upserts[0] == upserts[1]


@pytest.mark.parametrize("mode", ["down", "none"])
async def test_sparse_unavailable_stores_dense_only_and_flags_it(qdrant, embedder, mode):
    embedder["sparse"] = mode
    await emb.TextDocumentProcessor.embed_template(_template("1"))
    [point] = qdrant.calls[-1][1]["points"]
    assert set(point.vector) == {"dense"}
    assert point.payload["has_sparse"] is False


@pytest.mark.parametrize("error", [LLMUnavailable("down"), LLMTimeout("slow")])
async def test_dense_failure_raises_and_keeps_the_old_index(qdrant, embedder, error):
    embedder["dense_error"] = error
    with pytest.raises(type(error)):
        await emb.TextDocumentProcessor.embed_template(_template("1"))
    assert qdrant.calls == []


async def test_template_without_clauses_only_clears_its_points(qdrant, embedder):
    await emb.TextDocumentProcessor.embed_template(_template())
    assert [name for name, _ in qdrant.calls] == ["delete"]


async def test_qdrant_failure_is_typed(monkeypatch, embedder):
    monkeypatch.setattr(emb.TextDocumentProcessor, "qdrant", FakeQdrant(fail_on="upsert"))
    monkeypatch.setattr(emb.TextDocumentProcessor, "collection_name", "policies_test")
    with pytest.raises(LLMUnavailable):
        await emb.TextDocumentProcessor.embed_template(_template("1"))


async def test_uninitialized_index_raises_instead_of_returning_empty(monkeypatch, embedder):
    monkeypatch.setattr(emb.TextDocumentProcessor, "qdrant", None)
    with pytest.raises(LLMUnavailable):
        await emb.TextDocumentProcessor.retrieve_clauses_by_template_ids(["t1"], "clause")


def _policy_point(pid, clause_id, score):
    return SimpleNamespace(id=pid, score=score, payload={
        "clause_id": clause_id, "template_id": "t1", "title": f"T{clause_id}", "text": f"text {clause_id}",
        "country": "Algeria", "policy_type": "Employment", "version": 2,
    })


async def test_retrieval_is_hybrid_scoped_to_templates_and_reranked(qdrant, embedder):
    from app.services.embedding_client import RerankResult

    qdrant.points = [_policy_point("p1", "1", 0.03), _policy_point("p2", "2", 0.02)]
    embedder["rerank"] = [RerankResult(index=1, score=0.91), RerankResult(index=0, score=0.001)]
    result = await emb.TextDocumentProcessor.retrieve_clauses_by_template_ids(["t1"], "clause")
    [(name, kwargs)] = qdrant.calls
    assert name == "query_points" and kwargs["query"].fusion == "rrf"
    for branch in kwargs["prefetch"]:
        assert branch.filter.must[0].match.any == ["t1"]
    assert embedder["rerank_docs"] == ["T1\ntext 1", "T2\ntext 2"]
    # reranked best first, the 0.001 noise dropped by RETRIEVAL_MIN_SCORE
    [clause] = result.data
    assert (clause.clause_id, clause.template_id, clause.score, clause.version) == ("2", "t1", 0.91, 2)


async def test_retrieval_without_reranker_keeps_fused_order(qdrant, embedder):
    embedder["sparse"] = "none"
    qdrant.points = [_policy_point("p1", "1", 0.8), _policy_point("p2", "2", 0.4)]
    result = await emb.TextDocumentProcessor.retrieve_clauses_by_template_ids(["t1"], "clause")
    [(_, kwargs)] = qdrant.calls
    assert kwargs["using"] == "dense"
    assert [(c.clause_id, c.score) for c in result.data] == [("1", 0.8), ("2", 0.4)]


async def test_retrieval_with_no_templates_makes_no_call(qdrant, embedder):
    result = await emb.TextDocumentProcessor.retrieve_clauses_by_template_ids([], "clause")
    assert result.data == [] and qdrant.calls == []


async def test_init_creates_named_dense_and_sparse_collection(monkeypatch):
    client = FakeQdrant()
    await emb.TextDocumentProcessor.init(client, "policies_new")
    create = dict(client.calls)["create_collection"]
    assert create["vectors_config"]["dense"].size == settings.EMBED_DIM
    assert "sparse" in create["sparse_vectors_config"]
    assert dict(client.calls)["create_payload_index"]["field_name"] == "template_id"


async def test_init_leaves_an_existing_collection_alone():
    client = FakeQdrant(collections=["policies_new"])
    await emb.TextDocumentProcessor.init(client, "policies_new")
    assert client.calls == []

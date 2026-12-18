"""services/retrieval.py (#22, FR-LAW-02): RRF query shape, rerank,
threshold, and the reported degraded modes. Qdrant, the embedder and the
reranker are stubbed with fixed scores."""
from types import SimpleNamespace

import pytest
from qdrant_client.models import FieldCondition, Filter, MatchAny

from app.config import settings
from app.exceptions import LLMTimeout, LLMUnavailable
from app.services import retrieval as rt
from app.services.embedding_client import RerankResult, SparseVector


def _p(pid, score=0.5, text=None):
    return SimpleNamespace(id=pid, score=score, payload={"text": text or f"text {pid}"})


class FakeQdrant:
    def __init__(self, points=(), fail=None):
        self.points = list(points)
        self.fail = fail
        self.calls = []

    async def query_points(self, **kwargs):
        self.calls.append(kwargs)
        if self.fail:
            raise self.fail
        return SimpleNamespace(points=self.points)


@pytest.fixture
def embed(monkeypatch):
    state = {"sparse": SparseVector(indices=[5, 9], values=[0.4, 0.2]), "sparse_error": None,
             "rerank": None, "rerank_error": None, "rerank_inputs": None}

    async def dense(texts):
        return [[0.1, 0.2]]

    async def sparse(texts):
        if state["sparse_error"]:
            raise state["sparse_error"]
        return None if state["sparse"] is None else [state["sparse"]]

    async def rerank(query, documents, top_n=None):
        state["rerank_inputs"] = (query, documents)
        if state["rerank_error"]:
            raise state["rerank_error"]
        return state["rerank"]

    monkeypatch.setattr(rt.embedding_client, "embed_dense", dense)
    monkeypatch.setattr(rt.embedding_client, "embed_sparse", sparse)
    monkeypatch.setattr(rt.embedding_client, "rerank", rerank)
    return state


def text_of(p):
    return p.payload["text"]


# --- threshold ---------------------------------------------------------------------

def test_apply_threshold_keeps_best_first_above_cutoff_capped():
    hits = [rt.Hit(point=i, score=s) for i, s in enumerate([0.3, 0.9, 0.01, 0.5, 0.02])]
    kept = rt.apply_threshold(hits, min_score=0.02, top_k=3)
    assert [h.score for h in kept] == [0.9, 0.5, 0.3]


def test_apply_threshold_is_inclusive_and_can_drop_everything():
    assert [h.score for h in rt.apply_threshold([rt.Hit(1, 0.2)], 0.2, 5)] == [0.2]
    assert rt.apply_threshold([rt.Hit(1, 0.1)], 0.2, 5) == []


# --- query shape -------------------------------------------------------------------

async def test_hybrid_query_fuses_dense_and_sparse_with_rrf(embed):
    client = FakeQdrant([_p("a")])
    flt = Filter(must=[FieldCondition(key="template_id", match=MatchAny(any=["t1"]))])
    points, hybrid = await rt.hybrid_candidates(client, "col", "clause", query_filter=flt, limit=20)
    [call] = client.calls
    assert hybrid is True and len(points) == 1
    assert call["query"].fusion == "rrf" and call["limit"] == 20
    dense, sparse = call["prefetch"]
    assert (dense.using, sparse.using) == ("dense", "sparse")
    assert sparse.query.indices == [5, 9]
    # the filter must hold in both branches, not only after fusion
    assert dense.filter == flt and sparse.filter == flt and call["query_filter"] == flt


@pytest.mark.parametrize("sparse, error", [(None, None), (None, LLMUnavailable("down")), (SparseVector([], []), None)])
async def test_no_sparse_query_runs_dense_only(embed, sparse, error):
    embed["sparse"], embed["sparse_error"] = sparse, error
    client = FakeQdrant([_p("a")])
    _, hybrid = await rt.hybrid_candidates(client, "col", "clause")
    [call] = client.calls
    assert hybrid is False and call["using"] == "dense" and "prefetch" not in call
    assert call["limit"] == settings.RETRIEVAL_CANDIDATES


async def test_qdrant_failure_is_typed(embed):
    with pytest.raises(LLMUnavailable):
        await rt.hybrid_candidates(FakeQdrant(fail=ConnectionError("refused")), "col", "clause")


async def test_dense_embedder_failure_propagates(embed, monkeypatch):
    async def down(texts):
        raise LLMUnavailable("brev and ollama down")

    monkeypatch.setattr(rt.embedding_client, "embed_dense", down)
    with pytest.raises(LLMUnavailable):
        await rt.retrieve(FakeQdrant([_p("a")]), "col", "clause", text_of)


# --- rerank + threshold --------------------------------------------------------------

async def test_retrieve_reranks_then_thresholds(embed):
    points = [_p("a", 0.03), _p("b", 0.02), _p("c", 0.01)]
    embed["rerank"] = [RerankResult(index=2, score=0.97), RerankResult(index=0, score=0.40), RerankResult(index=1, score=0.001)]
    r = await rt.retrieve(FakeQdrant(points), "col", "clause", text_of, top_k=5, min_score=0.02)
    assert [h.point.id for h in r.hits] == ["c", "a"]  # reranker order, noise dropped
    assert [h.score for h in r.hits] == [0.97, 0.40]
    assert (r.candidates, r.hybrid, r.reranked, r.all_below_threshold) == (3, True, True, False)
    assert embed["rerank_inputs"] == ("clause", ["text a", "text b", "text c"])


async def test_everything_below_threshold_is_reported_as_such(embed):
    embed["rerank"] = [RerankResult(index=0, score=0.001)]
    r = await rt.retrieve(FakeQdrant([_p("a")]), "col", "clause", text_of, min_score=0.02)
    assert r.hits == [] and r.all_below_threshold


async def test_empty_index_is_not_below_threshold(embed):
    r = await rt.retrieve(FakeQdrant([]), "col", "clause", text_of)
    assert r.hits == [] and not r.all_below_threshold and embed["rerank_inputs"] is None


@pytest.mark.parametrize("error", [LLMUnavailable("no reranker on ollama"), LLMTimeout("slow")])
async def test_no_reranker_keeps_fused_order_without_threshold(embed, error):
    embed["rerank_error"] = error
    points = [_p("a", 0.03), _p("b", 0.001), _p("c", 0.0005)]
    r = await rt.retrieve(FakeQdrant(points), "col", "clause", text_of, top_k=2, min_score=0.5)
    assert r.reranked is False
    assert [h.point.id for h in r.hits] == ["a", "b"]  # capped, but nothing cut by min_score
    assert not r.all_below_threshold


async def test_defaults_come_from_settings(embed, monkeypatch):
    monkeypatch.setattr(settings, "RETRIEVAL_TOP_K", 1)
    monkeypatch.setattr(settings, "RETRIEVAL_MIN_SCORE", 0.5)
    embed["rerank"] = [RerankResult(index=0, score=0.9), RerankResult(index=1, score=0.6), RerankResult(index=2, score=0.4)]
    r = await rt.retrieve(FakeQdrant([_p("a"), _p("b"), _p("c")]), "col", "clause", text_of)
    assert [h.point.id for h in r.hits] == ["a"]

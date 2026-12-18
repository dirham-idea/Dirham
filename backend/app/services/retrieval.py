"""One retrieval path for policies and law (FR-LAW-02, #22).

1. Hybrid query in Qdrant: a dense and a sparse (bge-m3) prefetch, fused
   with Reciprocal Rank Fusion, `RETRIEVAL_CANDIDATES` deep.
2. Rerank the candidates with bge-reranker-v2-m3.
3. Keep those scoring at least `RETRIEVAL_MIN_SCORE`, at most
   `RETRIEVAL_TOP_K`.

Degraded modes are reported, never hidden (NFR-01):
- No sparse vector for the query (Ollama has no sparse head, or Brev's sparse
  server is down): the query runs dense-only and `hybrid` is False.
- No reranker (Ollama), or it failed: candidates keep their fused order, no
  threshold is applied (RRF scores aren't comparable to a relevance cut-off)
  and `reranked` is False. The caller decides whether that is acceptable.
An unreachable dense embedder or Qdrant still raises a typed LLM error.
"""
from dataclasses import dataclass, field
from typing import Any, Callable, List, Optional, Sequence

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Filter, Fusion, FusionQuery, Prefetch
from qdrant_client.models import SparseVector as QdrantSparseVector

from app.config import settings
from app.exceptions import LLMTimeout, LLMUnavailable
from app.logger import logger
from app.services import embedding_client
from app.services.llm import classify_llm_error

DENSE = "dense"
SPARSE = "sparse"


@dataclass
class Hit:
    point: Any  # the Qdrant ScoredPoint (id, payload, fused score)
    score: float  # rerank relevance when reranked, else the fused/dense score


@dataclass
class Retrieval:
    hits: List[Hit] = field(default_factory=list)
    candidates: int = 0  # how many came back from Qdrant before rerank/threshold
    hybrid: bool = False
    reranked: bool = False

    @property
    def all_below_threshold(self) -> bool:
        """Candidates existed but none was relevant enough: not the same thing
        as an empty index, and callers should say so."""
        return self.candidates > 0 and not self.hits


def apply_threshold(scored: Sequence[Hit], min_score: float, top_k: int) -> List[Hit]:
    """Best first, at or above min_score, at most top_k."""
    kept = [h for h in scored if h.score >= min_score]
    return sorted(kept, key=lambda h: h.score, reverse=True)[:top_k]


async def _query_sparse(text: str) -> Optional[QdrantSparseVector]:
    try:
        sparse = await embedding_client.embed_sparse([text])
    except (LLMUnavailable, LLMTimeout) as e:
        logger.warning("[retrieval] sparse embedder unavailable (%s): querying dense only", e.message)
        return None
    if not sparse or not sparse[0].indices:
        return None
    return QdrantSparseVector(indices=sparse[0].indices, values=sparse[0].values)


async def hybrid_candidates(
    client: AsyncQdrantClient,
    collection: str,
    text: str,
    query_filter: Optional[Filter] = None,
    limit: Optional[int] = None,
) -> tuple[list, bool]:
    """(points, hybrid): RRF over dense + sparse prefetches, or dense alone
    when there is no sparse query vector."""
    limit = limit or settings.RETRIEVAL_CANDIDATES
    [dense] = await embedding_client.embed_dense([text])
    sparse = await _query_sparse(text)
    try:
        if sparse is None:
            response = await client.query_points(
                collection_name=collection, query=dense, using=DENSE,
                query_filter=query_filter, limit=limit, with_payload=True,
            )
        else:
            response = await client.query_points(
                collection_name=collection,
                prefetch=[
                    Prefetch(query=dense, using=DENSE, filter=query_filter, limit=limit),
                    Prefetch(query=sparse, using=SPARSE, filter=query_filter, limit=limit),
                ],
                query=FusionQuery(fusion=Fusion.RRF),
                query_filter=query_filter,
                limit=limit,
                with_payload=True,
            )
    except Exception as e:
        raise classify_llm_error(e)
    return list(response.points), sparse is not None


async def retrieve(
    client: AsyncQdrantClient,
    collection: str,
    text: str,
    text_of: Callable[[Any], str],
    query_filter: Optional[Filter] = None,
    top_k: Optional[int] = None,
    min_score: Optional[float] = None,
    candidates: Optional[int] = None,
) -> Retrieval:
    """Hybrid search, rerank, threshold. `text_of(point)` gives the passage
    the reranker reads (usually the payload's text, maybe with a title)."""
    top_k = top_k or settings.RETRIEVAL_TOP_K
    min_score = settings.RETRIEVAL_MIN_SCORE if min_score is None else min_score
    points, hybrid = await hybrid_candidates(client, collection, text, query_filter, candidates)
    result = Retrieval(candidates=len(points), hybrid=hybrid)
    if not points:
        return result

    try:
        ranked = await embedding_client.rerank(text, [text_of(p) for p in points])
    except (LLMUnavailable, LLMTimeout) as e:
        logger.warning("[retrieval] reranker unavailable (%s): keeping fused order, no threshold", e.message)
        result.hits = [Hit(point=p, score=p.score) for p in points[:top_k]]
        return result

    result.reranked = True
    result.hits = apply_threshold([Hit(point=points[r.index], score=r.score) for r in ranked], min_score, top_k)
    dropped = len(points) - len(result.hits)
    if dropped:
        logger.info("[retrieval] kept %d of %d candidates (min score %.2f, top %d)", len(result.hits), len(points), min_score, top_k)
    return result

"""bge-m3 dense + sparse embeddings and bge-reranker-v2-m3 scores (FR-LAW-01).

On Brev each task is its own vLLM pooling server (one task per process since
vLLM v0.21): dense on /v1/embeddings, sparse via the token_classify task on
/pooling (paired with /tokenize, since the scores carry no token ids), and
rerank on /v1/rerank. Locally, Ollama serves the same bge-m3 for dense only.

Every failure raises a typed LLM error (FR-AI-04): an unreachable embedder
must never look like "no matching clauses" (NFR-01).
"""
import asyncio
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

import httpx

from app.config import settings
from app.exceptions import LLMInvalidOutput, LLMUnavailable
from app.logger import logger
from app.services.llm import classify_llm_error

# XLM-RoBERTa specials in bge-m3's vocabulary: <s>, <pad>, </s>, <unk>.
# FlagEmbedding drops them from the lexical weights, and so do we.
SPECIAL_TOKEN_IDS = frozenset({0, 1, 2, 3})
# bge-m3 (XLM-R tokenizer) wraps every input in <s> … </s>.
BOS_TOKEN_ID, EOS_TOKEN_ID = 0, 2

# Concurrent /tokenize calls per sparse batch (see embed_sparse).
TOKENIZE_CONCURRENCY = 16
# A reranked pair shares one context: the query (a clause) gets this share,
# the document (a law article or policy clause) the rest.
RERANK_QUERY_SHARE = 0.25


@dataclass(frozen=True)
class SparseVector:
    indices: List[int]
    values: List[float]


@dataclass(frozen=True)
class RerankResult:
    index: int
    score: float


def embed_provider() -> str:
    provider = (settings.EMBED_PROVIDER or "").lower()
    if provider:
        return provider
    return "brev" if settings.LLM_PROVIDER.lower() == "brev" else "ollama"


def _brev_headers() -> Dict[str, str]:
    key = settings.BREV_LLM_API_KEY
    return {"Authorization": f"Bearer {key}"} if key else {}


async def _post(url: str, payload: dict, headers: Optional[Dict[str, str]] = None) -> Any:
    """POST JSON and map every failure to a typed LLM error. Only the Brev
    servers get the Brev key: Ollama may be a remote box or Ollama Cloud,
    and must never receive it."""
    try:
        # Connect fails fast, read keeps EMBED_TIMEOUT: an absent fallback
        # (no Ollama on the VPS) held a policy save for a full minute.
        timeout = httpx.Timeout(settings.EMBED_TIMEOUT, connect=settings.LLM_CONNECT_TIMEOUT)
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, json=payload, headers=headers or {})
    except Exception as e:
        raise classify_llm_error(e)
    if resp.status_code >= 500 or resp.status_code in (401, 403, 404):
        raise LLMUnavailable(f"Embedding endpoint {url} answered HTTP {resp.status_code}")
    if resp.status_code >= 400:
        raise LLMInvalidOutput(f"Embedding endpoint {url} rejected the request (HTTP {resp.status_code})")
    try:
        return resp.json()
    except ValueError:
        raise LLMInvalidOutput(f"Embedding endpoint {url} returned non-JSON")


async def _token_count(base_url: str, model: str, text: str) -> int:
    tok = await _post(f"{base_url}/tokenize", {"model": model, "prompt": text}, _brev_headers())
    try:
        return len(tok["tokens"])
    except (KeyError, TypeError):
        raise LLMInvalidOutput("Tokenize response has an unexpected shape")


async def fit_to_context(base_url: str, text: str, max_tokens: int, model: Optional[str] = None) -> str:
    """The text, cut at the end until it is at most max_tokens tokens
    (specials included), as bge-m3 itself truncates. vLLM refuses a longer
    input with HTTP 400 instead, which failed a whole compliance check on one
    long clause. Only long texts cost a /tokenize: a text of at most half
    max_tokens characters fits even when normalization expands some (Arabic
    ligatures do) or a character is its own token."""
    if len(text) <= max_tokens // 2:
        return text
    model = model or settings.EMBED_MODEL
    count = await _token_count(base_url, model, text)
    if count <= max_tokens:
        return text
    original = count
    while count > max_tokens:
        text = text[: max(1, int(len(text) * max_tokens * 0.97 / count))]
        count = await _token_count(base_url, model, text)
    logger.warning(
        "[embedding] Input of %d tokens cut to %d to fit the %d-token context", original, count, max_tokens
    )
    return text


async def _fit_all(base_url: str, texts: List[str], max_tokens: int, model: Optional[str] = None) -> List[str]:
    return list(await asyncio.gather(*(fit_to_context(base_url, t, max_tokens, model) for t in texts)))


def parse_dense(body: Any, expected: int) -> List[List[float]]:
    try:
        rows = sorted(body["data"], key=lambda d: d.get("index", 0))
        vectors = [[float(x) for x in row["embedding"]] for row in rows]
    except (KeyError, TypeError, ValueError):
        raise LLMInvalidOutput("Dense embedding response has an unexpected shape")
    if len(vectors) != expected:
        raise LLMInvalidOutput(f"Asked for {expected} dense embeddings, got {len(vectors)}")
    for v in vectors:
        if len(v) != settings.EMBED_DIM:
            raise LLMInvalidOutput(f"Dense embedding has {len(v)} dims, expected EMBED_DIM={settings.EMBED_DIM}")
    return vectors


def lexical_weights(token_ids: Sequence[int], scores: Sequence[Any]) -> SparseVector:
    """Turn per-token scores into bge-m3 lexical weights: specials dropped,
    the max weight kept per token id, non-positive weights dropped (as
    FlagEmbedding does).

    vLLM returns one score per token, either for every token /tokenize
    returned or for all but the <s> … </s> pair around the input (what
    Brev's vLLM does), so both alignments are accepted; anything else is a
    shape we don't trust. Only that pair is dropped to align: an <unk> from
    an emoji or rare symbol is scored like any other token, and dropping it
    too shifted every weight after it onto the wrong token.
    """
    flat = [float(s[0]) if isinstance(s, (list, tuple)) else float(s) for s in scores]
    ids = list(token_ids)
    if len(flat) != len(ids):
        if len(flat) == len(ids) - 2 and ids and ids[0] == BOS_TOKEN_ID and ids[-1] == EOS_TOKEN_ID:
            ids = ids[1:-1]
        else:
            raise LLMInvalidOutput(
                f"Sparse scores ({len(flat)}) do not line up with the {len(token_ids)} tokens of the input"
            )
    best: Dict[int, float] = {}
    for token_id, weight in zip(ids, flat):
        if token_id in SPECIAL_TOKEN_IDS or weight <= 0:
            continue
        if weight > best.get(token_id, 0.0):
            best[token_id] = weight
    indices = sorted(best)
    return SparseVector(indices=indices, values=[best[i] for i in indices])


async def _embed_dense_brev(texts: List[str]) -> List[List[float]]:
    texts = await _fit_all(settings.EMBED_DENSE_URL, texts, settings.EMBED_MAX_TOKENS)
    body = await _post(
        f"{settings.EMBED_DENSE_URL}/v1/embeddings",
        {"model": settings.EMBED_MODEL, "input": texts},
        _brev_headers(),
    )
    return parse_dense(body, len(texts))


async def _embed_dense_ollama(texts: List[str]) -> List[List[float]]:
    body = await _post(
        f"{settings.OLLAMA_BASE_URL}/api/embed",
        {"model": settings.OLLAMA_EMBED_MODEL, "input": texts},
    )
    try:
        data = {"data": [{"index": i, "embedding": e} for i, e in enumerate(body["embeddings"])]}
    except (KeyError, TypeError):
        raise LLMInvalidOutput("Ollama embedding response has an unexpected shape")
    return parse_dense(data, len(texts))


async def embed_dense(texts: List[str]) -> List[List[float]]:
    if not texts:
        return []
    if embed_provider() == "ollama":
        return await _embed_dense_ollama(texts)
    try:
        return await _embed_dense_brev(texts)
    except LLMUnavailable as e:
        # Same model, same vector space: a Brev outage falls back to local
        # Ollama like the agents do (FR-AI-11), and says so.
        if settings.LLM_FALLBACK_PROVIDER.lower() != "ollama":
            raise
        logger.warning("[embedding] Brev dense embeddings unreachable, falling back to Ollama: %s", e.message)
        return await _embed_dense_ollama(texts)


async def embed_sparse(texts: List[str]) -> Optional[List[SparseVector]]:
    """Sparse vectors from Brev, or None when the provider has no sparse head
    (Ollama). An unreachable Brev raises: callers decide whether dense-only
    is acceptable, and must say so."""
    if not texts:
        return []
    if embed_provider() == "ollama":
        return None
    # Fitted first, so /pooling and /tokenize below see the same text.
    texts = await _fit_all(settings.EMBED_SPARSE_URL, texts, settings.EMBED_MAX_TOKENS)
    body = await _post(
        f"{settings.EMBED_SPARSE_URL}/pooling",
        {"model": settings.EMBED_MODEL, "task": "token_classify", "input": texts},
        _brev_headers(),
    )
    try:
        rows = body["data"]
        if len(rows) != len(texts):
            raise LLMInvalidOutput(f"Asked for {len(texts)} sparse embeddings, got {len(rows)}")
        scores = [row["data"] for row in rows]
    except (KeyError, TypeError):
        raise LLMInvalidOutput("Sparse embedding response has an unexpected shape")

    # /tokenize takes one prompt per call. Sequentially, a batch costs one
    # round trip per text (~2.5 texts/s through the tunnel on the JO corpus),
    # so the calls run concurrently, capped, in input order.
    limit = asyncio.Semaphore(TOKENIZE_CONCURRENCY)

    async def token_ids_of(text: str) -> List[int]:
        async with limit:
            tok = await _post(
                f"{settings.EMBED_SPARSE_URL}/tokenize", {"model": settings.EMBED_MODEL, "prompt": text}, _brev_headers()
            )
        try:
            return tok["tokens"]
        except (KeyError, TypeError):
            raise LLMInvalidOutput("Tokenize response has an unexpected shape")

    all_token_ids = await asyncio.gather(*(token_ids_of(t) for t in texts))
    return [lexical_weights(ids, token_scores) for ids, token_scores in zip(all_token_ids, scores)]


async def rerank(query: str, documents: List[str], top_n: Optional[int] = None) -> List[RerankResult]:
    """Scores for documents against query, best first. Brev only: there is
    no local reranker, so a non-Brev provider raises instead of returning an
    unranked list that would look ranked."""
    if not documents:
        return []
    if embed_provider() != "brev":
        raise LLMUnavailable("The reranker runs on Brev only (EMBED_PROVIDER=brev)")
    query_budget = int(settings.EMBED_MAX_TOKENS * RERANK_QUERY_SHARE)
    query = await fit_to_context(settings.RERANK_URL, query, query_budget, settings.RERANK_MODEL)
    documents = await _fit_all(
        settings.RERANK_URL, documents, settings.EMBED_MAX_TOKENS - query_budget, settings.RERANK_MODEL
    )
    payload: Dict[str, Any] = {"model": settings.RERANK_MODEL, "query": query, "documents": documents}
    if top_n is not None:
        payload["top_n"] = top_n
    body = await _post(f"{settings.RERANK_URL}/v1/rerank", payload, _brev_headers())
    try:
        results = [RerankResult(index=int(r["index"]), score=float(r["relevance_score"])) for r in body["results"]]
    except (KeyError, TypeError, ValueError):
        raise LLMInvalidOutput("Rerank response has an unexpected shape")
    if any(r.index < 0 or r.index >= len(documents) for r in results):
        raise LLMInvalidOutput("Rerank response points at a document that was not sent")
    return sorted(results, key=lambda r: r.score, reverse=True)


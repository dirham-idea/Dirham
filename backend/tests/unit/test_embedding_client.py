"""services/embedding_client.py (FR-LAW-01): response parsing, lexical-weight
aggregation, provider routing and error mapping. HTTP is stubbed with
httpx.MockTransport — no model output is tested."""
import httpx
import pytest

from app.config import settings
from app.exceptions import LLMInvalidOutput, LLMTimeout, LLMUnavailable
from app.services import embedding_client as ec


@pytest.fixture(autouse=True)
def _settings(monkeypatch):
    monkeypatch.setattr(settings, "EMBED_DIM", 3)
    monkeypatch.setattr(settings, "EMBED_PROVIDER", "brev")
    monkeypatch.setattr(settings, "LLM_FALLBACK_PROVIDER", "ollama")
    monkeypatch.setattr(settings, "EMBED_DENSE_URL", "http://dense")
    monkeypatch.setattr(settings, "EMBED_SPARSE_URL", "http://sparse")
    monkeypatch.setattr(settings, "RERANK_URL", "http://rerank")
    monkeypatch.setattr(settings, "OLLAMA_BASE_URL", "http://ollama")
    monkeypatch.setattr(settings, "BREV_LLM_API_KEY", "k")


def _route(monkeypatch, handler):
    """Send every httpx.AsyncClient request in embedding_client to handler."""
    real = httpx.AsyncClient

    def factory(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real(*args, **kwargs)

    monkeypatch.setattr(ec.httpx, "AsyncClient", factory)


# --- provider selection ------------------------------------------------------

@pytest.mark.parametrize(
    "embed, llm, expected",
    [("ollama", "brev", "ollama"), ("brev", "ollama", "brev"), (None, "brev", "brev"), (None, "ollama", "ollama"), (None, "openai", "ollama")],
)
def test_embed_provider(monkeypatch, embed, llm, expected):
    monkeypatch.setattr(settings, "EMBED_PROVIDER", embed)
    monkeypatch.setattr(settings, "LLM_PROVIDER", llm)
    assert ec.embed_provider() == expected


# --- lexical weights -----------------------------------------------------------

def test_lexical_weights_drops_specials_and_keeps_max_per_token():
    # <s> 10 20 10 </s>, one score per token including specials
    v = ec.lexical_weights([0, 10, 20, 10, 2], [0.9, 0.2, 0.5, 0.4, 0.9])
    assert v.indices == [10, 20]
    assert v.values == [0.4, 0.5]


def test_lexical_weights_accepts_scores_for_non_special_tokens_only():
    v = ec.lexical_weights([0, 10, 20, 2], [[0.3], [0.1]])
    assert v.indices == [10, 20]
    assert v.values == [0.3, 0.1]


def test_lexical_weights_keeps_alignment_when_the_input_has_an_unknown_token():
    # <s> 10 <unk> 20 </s>, scored without the <s> … </s> pair (Brev's vLLM):
    # the <unk> (an emoji) has its own score, so 20 must get 0.6, not 0.1.
    v = ec.lexical_weights([0, 10, 3, 20, 2], [0.4, 0.1, 0.6])
    assert v.indices == [10, 20]
    assert v.values == [0.4, 0.6]


def test_lexical_weights_with_unknown_tokens_and_scores_for_every_token():
    v = ec.lexical_weights([0, 10, 3, 3, 20, 2], [0.9, 0.4, 0.2, 0.3, 0.5, 0.9])
    assert v.indices == [10, 20]
    assert v.values == [0.4, 0.5]


def test_lexical_weights_drops_non_positive_weights():
    v = ec.lexical_weights([10, 20, 30], [0.0, -0.2, 0.7])
    assert v.indices == [30] and v.values == [0.7]


def test_lexical_weights_rejects_misaligned_scores():
    with pytest.raises(LLMInvalidOutput):
        ec.lexical_weights([0, 10, 20, 30, 2], [0.1, 0.2])
    # Two short, but not the <s> … </s> pair: nothing to align on.
    with pytest.raises(LLMInvalidOutput):
        ec.lexical_weights([10, 20, 30, 40], [0.1, 0.2])


# --- dense -----------------------------------------------------------------------

def test_parse_dense_orders_by_index_and_checks_dimension():
    body = {"data": [{"index": 1, "embedding": [4, 5, 6]}, {"index": 0, "embedding": [1, 2, 3]}]}
    assert ec.parse_dense(body, 2) == [[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]]
    with pytest.raises(LLMInvalidOutput):
        ec.parse_dense({"data": [{"index": 0, "embedding": [1, 2]}]}, 1)
    with pytest.raises(LLMInvalidOutput):
        ec.parse_dense(body, 3)
    with pytest.raises(LLMInvalidOutput):
        ec.parse_dense({"nope": []}, 1)


async def test_embed_dense_brev_sends_model_and_key(monkeypatch):
    seen = {}

    def handler(request: httpx.Request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [0.1, 0.2, 0.3]}]})

    _route(monkeypatch, handler)
    assert await ec.embed_dense(["clause"]) == [[0.1, 0.2, 0.3]]
    assert seen == {"url": "http://dense/v1/embeddings", "auth": "Bearer k"}


async def test_embed_dense_falls_back_to_ollama_when_brev_is_down(monkeypatch):
    def handler(request: httpx.Request):
        if request.url.host == "dense":
            raise httpx.ConnectError("refused")
        assert request.url.path == "/api/embed"
        # Ollama may be remote (Ollama Cloud): it must never get the Brev key.
        assert "authorization" not in request.headers
        return httpx.Response(200, json={"embeddings": [[1, 1, 1]]})

    _route(monkeypatch, handler)
    assert await ec.embed_dense(["clause"]) == [[1.0, 1.0, 1.0]]


async def test_embed_dense_without_fallback_raises_unavailable(monkeypatch):
    monkeypatch.setattr(settings, "LLM_FALLBACK_PROVIDER", "none")
    _route(monkeypatch, lambda r: (_ for _ in ()).throw(httpx.ConnectError("refused")))
    with pytest.raises(LLMUnavailable):
        await ec.embed_dense(["clause"])


async def test_embed_dense_timeout_raises_llm_timeout(monkeypatch):
    monkeypatch.setattr(settings, "EMBED_PROVIDER", "ollama")
    _route(monkeypatch, lambda r: (_ for _ in ()).throw(httpx.ReadTimeout("slow")))
    with pytest.raises(LLMTimeout):
        await ec.embed_dense(["clause"])


@pytest.mark.parametrize("status, error", [(503, LLMUnavailable), (401, LLMUnavailable), (422, LLMInvalidOutput)])
async def test_http_errors_are_typed(monkeypatch, status, error):
    monkeypatch.setattr(settings, "LLM_FALLBACK_PROVIDER", "none")
    _route(monkeypatch, lambda r: httpx.Response(status, json={}))
    with pytest.raises(error):
        await ec.embed_dense(["clause"])


async def test_embed_dense_empty_input_makes_no_call(monkeypatch):
    _route(monkeypatch, lambda r: pytest.fail("no request expected"))
    assert await ec.embed_dense([]) == []


# --- sparse ------------------------------------------------------------------------

async def test_embed_sparse_pairs_scores_with_tokenize(monkeypatch):
    def handler(request: httpx.Request):
        if request.url.path == "/pooling":
            return httpx.Response(200, json={"data": [{"data": [0.0, 0.6, 0.2, 0.0]}]})
        assert request.url.path == "/tokenize"
        return httpx.Response(200, json={"tokens": [0, 42, 7, 2]})

    _route(monkeypatch, handler)
    [vector] = await ec.embed_sparse(["المادة 18"])
    assert vector.indices == [7, 42]
    assert vector.values == [0.2, 0.6]


async def test_embed_sparse_is_none_on_ollama(monkeypatch):
    monkeypatch.setattr(settings, "EMBED_PROVIDER", "ollama")
    _route(monkeypatch, lambda r: pytest.fail("no request expected"))
    assert await ec.embed_sparse(["x"]) is None


async def test_embed_sparse_rejects_wrong_row_count(monkeypatch):
    _route(monkeypatch, lambda r: httpx.Response(200, json={"data": []}))
    with pytest.raises(LLMInvalidOutput):
        await ec.embed_sparse(["x"])


async def test_embed_sparse_tokenizes_concurrently_capped_and_in_order(monkeypatch):
    """/tokenize runs one call per text: they overlap (bulk ingest speed) but
    never more than TOKENIZE_CONCURRENCY at once, and each text keeps its own
    token ids even when replies come back out of order."""
    import asyncio

    monkeypatch.setattr(ec, "TOKENIZE_CONCURRENCY", 3)
    texts = [f"t{i}" for i in range(8)]
    in_flight = {"now": 0, "max": 0}

    async def fake_post(url, payload, headers=None):
        if url.endswith("/pooling"):
            return {"data": [{"data": [1.0]} for _ in texts]}
        in_flight["now"] += 1
        in_flight["max"] = max(in_flight["max"], in_flight["now"])
        i = int(payload["prompt"][1:])
        await asyncio.sleep(0.001 * (8 - i))  # later texts answer first
        in_flight["now"] -= 1
        return {"tokens": [100 + i]}

    monkeypatch.setattr(ec, "_post", fake_post)
    vectors = await ec.embed_sparse(texts)
    assert [v.indices for v in vectors] == [[100 + i] for i in range(8)]
    assert in_flight["max"] == 3


# --- fitting long texts to the context -------------------------------------------------

def _tokenizing_post(calls, chars_per_token=2):
    """A fake Brev: /tokenize counts one token per chars_per_token characters
    plus <s> … </s>; every other endpoint records what it was sent."""
    async def fake_post(url, payload, headers=None):
        if url.endswith("/tokenize"):
            calls.append(("tokenize", url, payload["model"]))
            return {"tokens": [0] + [7] * (len(payload["prompt"]) // chars_per_token) + [2]}
        calls.append(("call", url, payload))
        if url.endswith("/v1/embeddings"):
            return {"data": [{"index": i, "embedding": [0.0] * settings.EMBED_DIM} for i in range(len(payload["input"]))]}
        if url.endswith("/v1/rerank"):
            return {"results": [{"index": i, "relevance_score": 0.5} for i in range(len(payload["documents"]))]}
        raise AssertionError(url)
    return fake_post


async def test_short_texts_are_sent_as_they_are_without_counting_tokens(monkeypatch):
    monkeypatch.setattr(settings, "EMBED_MAX_TOKENS", 100)
    calls = []
    monkeypatch.setattr(ec, "_post", _tokenizing_post(calls))
    assert await ec.fit_to_context("http://x", "a" * 50, 100) == "a" * 50
    assert calls == []


async def test_a_long_text_that_fits_is_left_whole(monkeypatch):
    calls = []
    monkeypatch.setattr(ec, "_post", _tokenizing_post(calls))
    text = "a" * 150  # 75 + 2 tokens
    assert await ec.fit_to_context("http://x", text, 100) == text
    assert len(calls) == 1


async def test_a_text_over_the_context_is_cut_at_the_end_until_it_fits(monkeypatch):
    calls = []
    monkeypatch.setattr(ec, "_post", _tokenizing_post(calls))
    text = "".join(chr(65 + i % 26) for i in range(1000))  # 502 tokens
    fitted = await ec.fit_to_context("http://x", text, 100)
    assert text.startswith(fitted)
    assert len(fitted) // 2 + 2 <= 100
    assert len(fitted) > 150  # cut to fit, not to nothing


async def test_dense_embeddings_send_fitted_texts(monkeypatch):
    monkeypatch.setattr(settings, "EMBED_MAX_TOKENS", 100)
    monkeypatch.setattr(settings, "EMBED_PROVIDER", "brev")
    calls = []
    monkeypatch.setattr(ec, "_post", _tokenizing_post(calls))
    await ec.embed_dense(["short", "x" * 1000])
    sent = next(p for kind, url, p in calls if kind == "call")["input"]
    assert sent[0] == "short"
    assert len(sent[1]) // 2 + 2 <= 100


async def test_rerank_fits_query_and_documents_into_one_context(monkeypatch):
    monkeypatch.setattr(settings, "EMBED_MAX_TOKENS", 400)
    monkeypatch.setattr(settings, "EMBED_PROVIDER", "brev")
    calls = []
    monkeypatch.setattr(ec, "_post", _tokenizing_post(calls))
    await ec.rerank("q" * 2000, ["d" * 2000, "short doc"])
    payload = next(p for kind, url, p in calls if kind == "call")
    query_tokens = len(payload["query"]) // 2 + 2
    assert query_tokens <= 100  # its share of the 400
    assert len(payload["documents"][0]) // 2 + 2 <= 400 - 100
    assert payload["documents"][1] == "short doc"
    # The reranker's /tokenize is asked with the reranker's model name.
    assert {m for kind, url, m in calls if kind == "tokenize"} == {settings.RERANK_MODEL}


# --- rerank --------------------------------------------------------------------------

async def test_rerank_sorts_best_first(monkeypatch):
    body = {"results": [{"index": 0, "relevance_score": 0.1}, {"index": 1, "relevance_score": 0.9}]}
    _route(monkeypatch, lambda r: httpx.Response(200, json=body))
    results = await ec.rerank("q", ["a", "b"])
    assert [(r.index, r.score) for r in results] == [(1, 0.9), (0, 0.1)]


async def test_rerank_rejects_unknown_document_index(monkeypatch):
    _route(monkeypatch, lambda r: httpx.Response(200, json={"results": [{"index": 5, "relevance_score": 1}]}))
    with pytest.raises(LLMInvalidOutput):
        await ec.rerank("q", ["a"])


async def test_rerank_off_brev_raises_instead_of_returning_unranked(monkeypatch):
    monkeypatch.setattr(settings, "EMBED_PROVIDER", "ollama")
    with pytest.raises(LLMUnavailable):
        await ec.rerank("q", ["a"])

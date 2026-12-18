import httpx
from fastapi import APIRouter
from qdrant_client import AsyncQdrantClient

from app.config import settings
from app.services.embedding_client import embed_provider
from app.services.law_graph import LawGraph

router = APIRouter(prefix="/health", tags=["Health"])

_HOSTED_MODEL_BY_PROVIDER = {
    "brev": lambda: settings.BREV_LLM_MODEL,
    "openai-compatible": lambda: settings.GROQ_MODEL,
    "openai": lambda: settings.OPENAI_MODEL,
    "anthropic": lambda: settings.ANTHROPIC_MODEL,
    "google": lambda: settings.GOOGLE_MODEL,
}

# The reachable base_url/host per provider, reported so the UI/operator can
# tell which endpoint is being hit — never the API key.
_HOST_BY_PROVIDER = {
    "ollama": lambda: settings.OLLAMA_BASE_URL,
    "brev": lambda: settings.BREV_LLM_BASE_URL,
    "openai-compatible": lambda: settings.GROQ_BASE_URL,
}


async def _check_ollama() -> dict:
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.get(f"{settings.OLLAMA_BASE_URL}/api/tags")
            resp.raise_for_status()
            available = {m["name"] for m in resp.json().get("models", [])}
    except Exception as e:
        return {"reachable": False, "error": str(e)}

    required = {settings.OLLAMA_MODEL, settings.SUGGESTIONS_OLLAMA_MODEL, settings.OLLAMA_EMBED_MODEL}
    return {
        "reachable": True,
        "models_available": sorted(available),
        "missing_models": sorted(m for m in required if not _ollama_has(m, available)),
    }


def _ollama_has(model: str, available: set[str]) -> bool:
    """Ollama lists an untagged pull as `<name>:latest`, so a configured
    `nomic-embed-text` must match `nomic-embed-text:latest` — an exact
    comparison reported pulled models as missing."""
    return model in available or (":" not in model and f"{model}:latest" in available)


async def _check_brev() -> dict:
    if not settings.BREV_LLM_BASE_URL or not settings.BREV_LLM_API_KEY:
        return {"reachable": False, "error": "BREV_LLM_BASE_URL/BREV_LLM_API_KEY are not configured"}
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.get(
                f"{settings.BREV_LLM_BASE_URL}/models",
                headers={"Authorization": f"Bearer {settings.BREV_LLM_API_KEY}"},
            )
            resp.raise_for_status()
    except Exception as e:
        return {"reachable": False, "error": str(e)}
    return {"reachable": True}


async def _check_hosted_provider(provider: str) -> dict:
    """A bounded, cheap reachability call per hosted provider (listing
    models — no completion tokens spent) so `reachable` reflects the
    provider actually answering, not just that a key string is set (a
    configured-but-expired/revoked key must not be reported as healthy)."""
    key_field = {
        "openai-compatible": "GROQ_API_KEY",
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "google": "GOOGLE_API_KEY",
    }.get(provider)
    api_key = getattr(settings, key_field, None) if key_field else None
    if not api_key:
        return {"reachable": False, "error": f"{key_field} is not configured"}

    try:
        async with httpx.AsyncClient(timeout=5) as client:
            if provider == "openai-compatible":
                resp = await client.get(f"{settings.GROQ_BASE_URL}/models", headers={"Authorization": f"Bearer {api_key}"})
            elif provider == "openai":
                resp = await client.get("https://api.openai.com/v1/models", headers={"Authorization": f"Bearer {api_key}"})
            elif provider == "anthropic":
                resp = await client.get(
                    "https://api.anthropic.com/v1/models",
                    headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"},
                )
            elif provider == "google":
                resp = await client.get(
                    "https://generativelanguage.googleapis.com/v1beta/models", params={"key": api_key}
                )
            else:
                return {"reachable": False, "error": f"No reachability check implemented for '{provider}'"}
            resp.raise_for_status()
    except Exception as e:
        return {"reachable": False, "error": str(e)}

    return {"reachable": True}


async def _check_qdrant() -> dict:
    client = None
    try:
        client = AsyncQdrantClient(url=settings.QDRANT_URL, timeout=5)
        await client.get_collections()
        return {"reachable": True}
    except Exception as e:
        return {"reachable": False, "error": str(e)}
    finally:
        if client is not None:
            try:
                await client.close()
            except Exception:
                pass


async def _check_hermes() -> dict:
    """Hermes Agent (AI Chat, FR-AI-10) is a separate service from the
    LLM_PROVIDER pipeline agents use — checked independently so the chat
    UI can disable itself without affecting extraction/compliance/
    suggestions, and vice versa."""
    if not settings.HERMES_BASE_URL:
        return {"reachable": False, "error": "HERMES_BASE_URL is not configured"}
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            headers = {"Authorization": f"Bearer {settings.HERMES_API_KEY}"} if settings.HERMES_API_KEY else {}
            resp = await client.get(f"{settings.HERMES_BASE_URL}/models", headers=headers)
            resp.raise_for_status()
    except Exception as e:
        return {"reachable": False, "error": str(e)}
    return {"reachable": True}


async def _check_vllm_server(base_url: str) -> dict:
    headers = {"Authorization": f"Bearer {settings.BREV_LLM_API_KEY}"} if settings.BREV_LLM_API_KEY else {}
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.get(f"{base_url}/v1/models", headers=headers)
            resp.raise_for_status()
    except Exception as e:
        return {"reachable": False, "host": base_url, "error": str(e)}
    return {"reachable": True, "host": base_url}


async def _check_embeddings() -> dict:
    """bge-m3 embedder + reranker (FR-LAW-01). On Brev each pooling task is
    its own server, so each is reported; on Ollama only dense exists, and
    sparse/reranker are reported as not available rather than as healthy."""
    provider = embed_provider()
    if provider == "brev":
        return {
            "provider": "brev",
            "model": settings.EMBED_MODEL,
            "dense": await _check_vllm_server(settings.EMBED_DENSE_URL),
            "sparse": await _check_vllm_server(settings.EMBED_SPARSE_URL),
            "reranker": {"model": settings.RERANK_MODEL, **await _check_vllm_server(settings.RERANK_URL)},
        }
    ollama = await _check_ollama()
    dense = {"reachable": False, "host": settings.OLLAMA_BASE_URL, "error": ollama.get("error")}
    if ollama.get("reachable"):
        present = _ollama_has(settings.OLLAMA_EMBED_MODEL, set(ollama.get("models_available", [])))
        dense = {"reachable": present, "host": settings.OLLAMA_BASE_URL}
        if not present:
            dense["error"] = f"{settings.OLLAMA_EMBED_MODEL} is not pulled"
    unavailable = {"reachable": False, "error": "only served on Brev (EMBED_PROVIDER=brev)"}
    return {
        "provider": "ollama",
        "model": settings.OLLAMA_EMBED_MODEL,
        "dense": dense,
        "sparse": unavailable,
        "reranker": {"model": settings.RERANK_MODEL, **unavailable},
    }


async def _check_provider(provider: str) -> dict:
    if provider == "ollama":
        return await _check_ollama()
    if provider == "brev":
        return await _check_brev()
    return await _check_hosted_provider(provider)


@router.get("/graph")
async def graph_health():
    """Law graph (Neo4j, FR-LAW-03) reachability. Never a credential."""
    return await LawGraph.health()


@router.get("/llm")
async def llm_health():
    """Reachability of the configured LLM provider, its fallback and Qdrant
    (FR-AI-05, FR-AI-11). Intended for the UI to gate/disable AI actions
    with an explanation. Never includes a key or credential — only
    reachability, model names and hosts."""
    provider = settings.LLM_PROVIDER.lower()
    fallback_provider = settings.LLM_FALLBACK_PROVIDER.lower()

    llm_status = await _check_provider(provider)
    qdrant_status = await _check_qdrant()
    hermes_status = await _check_hermes()
    embeddings_status = await _check_embeddings()
    graph_status = await LawGraph.health()

    model = settings.OLLAMA_MODEL if provider == "ollama" else None
    if provider in _HOSTED_MODEL_BY_PROVIDER:
        model = _HOSTED_MODEL_BY_PROVIDER[provider]()

    primary_reachable = bool(llm_status.get("reachable"))

    fallback_status = None
    fallback_reachable = False
    if fallback_provider != "none" and fallback_provider != provider:
        fallback_status = await _check_provider(fallback_provider)
        fallback_reachable = bool(fallback_status.get("reachable")) and not fallback_status.get("missing_models")

    active = None
    if primary_reachable:
        active = provider
    elif fallback_reachable:
        active = fallback_provider

    return {
        # Kept for backward compatibility with existing callers (e.g. the
        # frontend's healthActions.getLlmHealth) alongside the new fields.
        "provider": provider,
        "model": model,
        "embed_model": embeddings_status["model"],
        "embeddings": embeddings_status,
        "llm": llm_status,
        "qdrant": qdrant_status,
        "hermes": hermes_status,
        "graph": graph_status,
        "primary": {
            "reachable": primary_reachable,
            "model": model,
            "host": _HOST_BY_PROVIDER[provider]() if provider in _HOST_BY_PROVIDER else None,
        },
        "fallback": {
            "provider": fallback_provider if fallback_provider != "none" else None,
            "reachable": fallback_status.get("reachable") if fallback_status else None,
            "missing_models": fallback_status.get("missing_models") if fallback_status else None,
        },
        "active": active,
    }

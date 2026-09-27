import httpx
from fastapi import APIRouter
from qdrant_client import AsyncQdrantClient

from app.config import settings

router = APIRouter(prefix="/health", tags=["Health"])

_HOSTED_MODEL_BY_PROVIDER = {
    "openai-compatible": lambda: settings.GROQ_MODEL,
    "openai": lambda: settings.OPENAI_MODEL,
    "anthropic": lambda: settings.ANTHROPIC_MODEL,
    "google": lambda: settings.GOOGLE_MODEL,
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
        "missing_models": sorted(required - available),
    }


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


@router.get("/llm")
async def llm_health():
    """Reachability of the configured LLM provider and Qdrant (FR-AI-05).
    Intended for the UI to gate/disable AI actions with an explanation."""
    provider = settings.LLM_PROVIDER.lower()
    llm_status = await (_check_ollama() if provider == "ollama" else _check_hosted_provider(provider))
    qdrant_status = await _check_qdrant()

    model = settings.OLLAMA_MODEL if provider == "ollama" else None
    if provider in _HOSTED_MODEL_BY_PROVIDER:
        model = _HOSTED_MODEL_BY_PROVIDER[provider]()

    return {
        "provider": provider,
        "model": model,
        "embed_model": settings.OLLAMA_EMBED_MODEL,
        "llm": llm_status,
        "qdrant": qdrant_status,
    }

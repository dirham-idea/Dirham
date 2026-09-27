import httpx
from fastapi import APIRouter
from qdrant_client import AsyncQdrantClient

from app.config import settings

router = APIRouter(prefix="/health", tags=["Health"])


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
    # No live call for hosted providers here — just whether a key is
    # configured. A real call would cost money/quota on every health poll.
    key_field = {
        "openai-compatible": "GROQ_API_KEY",
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "google": "GOOGLE_API_KEY",
    }.get(provider)
    key_present = bool(getattr(settings, key_field, None)) if key_field else False
    return {
        "reachable": key_present,
        "note": "reachability inferred from API key presence, not a live call",
    }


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

    return {
        "provider": provider,
        "model": settings.OLLAMA_MODEL if provider == "ollama" else None,
        "embed_model": settings.OLLAMA_EMBED_MODEL,
        "llm": llm_status,
        "qdrant": qdrant_status,
    }

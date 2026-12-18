"""Speech to text for Dirham Avocat's meeting recordings: Whisper served by
vLLM on the Brev instance (OpenAI-compatible /v1/audio/transcriptions).

A transcriber that is down, slow or answers nothing raises a typed LLM
error, never an empty transcript: an empty one would read as "the client
said nothing" (NFR-01).
"""
from typing import Optional

import httpx

from app.config import settings
from app.exceptions import LLMInvalidOutput, LLMTimeout, LLMUnavailable
from app.logger import logger

# The languages a lawyer picks in the app. None lets Whisper detect it,
# which is the right call for Darija mixed with French.
LANGUAGES = {"fr", "ar"}


async def transcribe(audio: bytes, filename: str, content_type: str, language: Optional[str] = None) -> str:
    data = {"model": settings.ASR_MODEL, "response_format": "json", "temperature": "0"}
    if language in LANGUAGES:
        data["language"] = language
    headers = {"Authorization": f"Bearer {settings.BREV_LLM_API_KEY}"} if settings.BREV_LLM_API_KEY else {}
    url = settings.ASR_URL.rstrip("/") + "/audio/transcriptions"
    try:
        async with httpx.AsyncClient(timeout=settings.ASR_TIMEOUT) as client:
            res = await client.post(url, data=data, files={"file": (filename, audio, content_type)}, headers=headers)
    except httpx.TimeoutException as e:
        raise LLMTimeout(f"Transcription took longer than {settings.ASR_TIMEOUT}s.") from e
    except httpx.HTTPError as e:
        raise LLMUnavailable("The transcription server is unreachable (is the Brev tunnel open?).") from e
    if res.status_code != 200:
        logger.error(f"[ASR] {res.status_code}: {res.text[:300]}")
        raise LLMUnavailable(f"The transcription server answered {res.status_code}.")
    try:
        text = (res.json().get("text") or "").strip()
    except ValueError as e:
        raise LLMInvalidOutput("The transcription server answered something that isn't JSON.") from e
    if not text:
        raise LLMInvalidOutput("No speech was recognized in the recording.")
    logger.info(f"[ASR] {len(audio) // 1024} KB -> {len(text)} chars (language={language or 'auto'})")
    return text

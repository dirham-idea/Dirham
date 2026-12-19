"""Speech to text for Dirham Avocat's meeting recordings: ElevenLabs Scribe
(hosted, when ELEVEN_LABS_API_KEY is set), or Whisper served by vLLM on the
Brev instance (OpenAI-compatible /v1/audio/transcriptions). ASR_PROVIDER
forces one.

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


ELEVENLABS_URL = "https://api.elevenlabs.io/v1/speech-to-text"


def asr_provider() -> str:
    explicit = (settings.ASR_PROVIDER or "").strip().lower()
    if explicit:
        return explicit
    return "elevenlabs" if settings.ELEVEN_LABS_API_KEY else "whisper"


def _request(audio: bytes, filename: str, content_type: str, language: Optional[str]) -> tuple[str, dict, dict, str]:
    """(url, form data, headers, label) for the configured provider."""
    provider = asr_provider()
    if provider == "elevenlabs":
        if not settings.ELEVEN_LABS_API_KEY:
            raise LLMUnavailable("ASR_PROVIDER=elevenlabs but ELEVEN_LABS_API_KEY is not configured.")
        data = {"model_id": settings.ELEVENLABS_ASR_MODEL, "tag_audio_events": "false"}
        if language in LANGUAGES:
            data["language_code"] = language
        return ELEVENLABS_URL, data, {"xi-api-key": settings.ELEVEN_LABS_API_KEY}, "ElevenLabs"
    if provider == "whisper":
        data = {"model": settings.ASR_MODEL, "response_format": "json", "temperature": "0"}
        if language in LANGUAGES:
            data["language"] = language
        headers = {"Authorization": f"Bearer {settings.BREV_LLM_API_KEY}"} if settings.BREV_LLM_API_KEY else {}
        return settings.ASR_URL.rstrip("/") + "/audio/transcriptions", data, headers, "Whisper"
    raise LLMUnavailable(f"Unsupported ASR_PROVIDER '{provider}'.")


async def transcribe(audio: bytes, filename: str, content_type: str, language: Optional[str] = None) -> str:
    url, data, headers, label = _request(audio, filename, content_type, language)
    try:
        async with httpx.AsyncClient(timeout=settings.ASR_TIMEOUT) as client:
            res = await client.post(url, data=data, files={"file": (filename, audio, content_type)}, headers=headers)
    except httpx.TimeoutException as e:
        raise LLMTimeout(f"Transcription took longer than {settings.ASR_TIMEOUT}s.") from e
    except httpx.HTTPError as e:
        hint = " (is the Brev tunnel open?)" if label == "Whisper" else ""
        raise LLMUnavailable(f"The transcription server ({label}) is unreachable{hint}.") from e
    if res.status_code != 200:
        logger.error(f"[ASR] {label} {res.status_code}: {res.text[:300]}")
        raise LLMUnavailable(f"The transcription server ({label}) answered {res.status_code}.")
    try:
        text = (res.json().get("text") or "").strip()
    except ValueError as e:
        raise LLMInvalidOutput("The transcription server answered something that isn't JSON.") from e
    if not text:
        raise LLMInvalidOutput("No speech was recognized in the recording.")
    logger.info(f"[ASR] {label} {len(audio) // 1024} KB -> {len(text)} chars (language={language or 'auto'})")
    return text

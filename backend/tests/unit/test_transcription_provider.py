import pytest

from app.config import settings
from app.exceptions import LLMUnavailable
from app.services import transcription


@pytest.fixture
def asr(monkeypatch):
    def set_(provider=None, key=None):
        monkeypatch.setattr(settings, "ASR_PROVIDER", provider)
        monkeypatch.setattr(settings, "ELEVEN_LABS_API_KEY", key)
    return set_


def test_elevenlabs_when_key_set(asr):
    asr(key="k")
    url, data, headers, label = transcription._request(b"x", "a.webm", "audio/webm", "fr")
    assert label == "ElevenLabs"
    assert url == transcription.ELEVENLABS_URL
    assert data["language_code"] == "fr"
    assert headers == {"xi-api-key": "k"}


def test_whisper_without_key(asr):
    asr()
    url, data, _, label = transcription._request(b"x", "a.webm", "audio/webm", None)
    assert label == "Whisper"
    assert url.endswith("/audio/transcriptions")
    assert "language" not in data


def test_explicit_whisper_wins_over_key(asr):
    asr(provider="whisper", key="k")
    assert transcription._request(b"x", "a", "audio/webm", None)[3] == "Whisper"


def test_elevenlabs_without_key_fails_loudly(asr):
    asr(provider="elevenlabs")
    with pytest.raises(LLMUnavailable):
        transcription._request(b"x", "a", "audio/webm", None)


def test_unknown_provider_fails(asr):
    asr(provider="nope")
    with pytest.raises(LLMUnavailable):
        transcription._request(b"x", "a", "audio/webm", None)

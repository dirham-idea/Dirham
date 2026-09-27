"""stream_suggestions' brev/openai-compatible path and its Ollama fallback
(FR-AI-11): a failure before any token falls back to Ollama, a failure
after tokens were already yielded surfaces as a StreamedError instead."""
from app.config import settings
from app.services import suggestions as suggestions_service
from app.services.suggestions import StreamedError, StreamedSuggestion, stream_suggestions


class _FakeDelta:
    def __init__(self, content):
        self.content = content


class _FakeChoice:
    def __init__(self, content):
        self.delta = _FakeDelta(content)


class _FakeChunk:
    def __init__(self, content):
        self.choices = [_FakeChoice(content)]


class _FakeStream:
    """Async iterator over pre-chunked text, optionally raising mid-stream."""

    def __init__(self, chunks, error_after=None):
        self._chunks = list(chunks)
        self._error_after = error_after
        self._yielded = 0

    def __aiter__(self):
        return self

    async def __anext__(self):
        if self._error_after is not None and self._yielded >= self._error_after:
            raise ConnectionError("boom")
        if not self._chunks:
            raise StopAsyncIteration
        self._yielded += 1
        return _FakeChunk(self._chunks.pop(0))


class _FakeCompletions:
    def __init__(self, stream=None, error=None):
        self._stream = stream
        self._error = error

    async def create(self, **kwargs):
        if self._error:
            raise self._error
        return self._stream


class _FakeChat:
    def __init__(self, stream=None, error=None):
        self.completions = _FakeCompletions(stream, error)


class _FakeAsyncOpenAI:
    def __init__(self, stream=None, error=None):
        self.chat = _FakeChat(stream, error)


def _suggestion_line() -> str:
    return (
        '{"type": "suggestion", "suggestion": {"title": "Add a cap", "action": "add", '
        '"tags": [], "body": "text", "relevance_score": 0.9}}\n'
    )


async def test_brev_connect_failure_before_any_token_falls_back_to_ollama(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "brev")
    monkeypatch.setattr(settings, "LLM_FALLBACK_PROVIDER", "ollama")
    monkeypatch.setattr(settings, "BREV_LLM_BASE_URL", "http://x/v1")
    monkeypatch.setattr(settings, "BREV_LLM_API_KEY", "k")

    monkeypatch.setattr(
        suggestions_service.openai,
        "AsyncOpenAI",
        lambda **kw: _FakeAsyncOpenAI(error=ConnectionError("brev unreachable")),
    )

    async def _fake_ollama_stream(prompt, query):
        yield StreamedSuggestion.model_validate(
            {"suggestion": {"title": "From Ollama", "action": "add", "tags": [], "body": "b", "relevance_score": 0.5}}
        )

    monkeypatch.setattr(suggestions_service, "_stream_from_ollama", _fake_ollama_stream)

    items = [item async for item in stream_suggestions("contract text")]

    assert len(items) == 1
    assert items[0].suggestion.title == "From Ollama"


async def test_brev_failure_after_first_token_yields_streamed_error_not_fallback(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "brev")
    monkeypatch.setattr(settings, "LLM_FALLBACK_PROVIDER", "ollama")
    monkeypatch.setattr(settings, "BREV_LLM_BASE_URL", "http://x/v1")
    monkeypatch.setattr(settings, "BREV_LLM_API_KEY", "k")

    stream = _FakeStream([_suggestion_line()], error_after=1)
    monkeypatch.setattr(suggestions_service.openai, "AsyncOpenAI", lambda **kw: _FakeAsyncOpenAI(stream=stream))

    async def _fail_if_called(prompt, query):
        raise AssertionError("must not fall back once a token was already yielded")
        yield  # pragma: no cover

    monkeypatch.setattr(suggestions_service, "_stream_from_ollama", _fail_if_called)

    items = [item async for item in stream_suggestions("contract text")]

    assert len(items) == 2
    assert isinstance(items[0], StreamedSuggestion)
    assert isinstance(items[1], StreamedError)


async def test_no_fallback_configured_surfaces_typed_error(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "brev")
    monkeypatch.setattr(settings, "LLM_FALLBACK_PROVIDER", "none")
    monkeypatch.setattr(settings, "BREV_LLM_BASE_URL", "")
    monkeypatch.setattr(settings, "BREV_LLM_API_KEY", None)

    items = [item async for item in stream_suggestions("contract text")]

    assert len(items) == 1
    assert isinstance(items[0], StreamedError)


async def test_unsupported_provider_yields_typed_error(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "anthropic")

    items = [item async for item in stream_suggestions("contract text")]

    assert len(items) == 1
    assert isinstance(items[0], StreamedError)
    assert "anthropic" in items[0].message

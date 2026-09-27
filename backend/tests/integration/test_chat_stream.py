"""POST /chat/stream (#62): SSE event shaping and error mapping. Hermes is
always stubbed — never a real LLM call."""
from app.api import chat as chat_api
from app.config import settings
from tests.conftest import register


class _FakeDelta:
    def __init__(self, content=None, tool_calls=None):
        self.content = content
        self.tool_calls = tool_calls


class _FakeFunction:
    def __init__(self, name, arguments):
        self.name = name
        self.arguments = arguments


class _FakeToolCall:
    def __init__(self, name, arguments):
        self.function = _FakeFunction(name, arguments)


class _FakeChoice:
    def __init__(self, delta):
        self.delta = delta


class _FakeChunk:
    def __init__(self, delta):
        self.choices = [_FakeChoice(delta)]


class _FakeStream:
    def __init__(self, chunks):
        self._chunks = list(chunks)

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self._chunks:
            raise StopAsyncIteration
        return self._chunks.pop(0)


class _FakeCompletions:
    def __init__(self, stream=None, error=None):
        self._stream = stream
        self._error = error

    async def create(self, **kwargs):
        self._captured_kwargs = kwargs
        if self._error:
            raise self._error
        return self._stream


class _FakeChat:
    def __init__(self, stream=None, error=None):
        self.completions = _FakeCompletions(stream, error)


class _FakeAsyncOpenAI:
    def __init__(self, **kwargs):
        self.captured_init_kwargs = kwargs
        self.chat = _FakeChat(_shared_stream, _shared_error)


_shared_stream = None
_shared_error = None


def _parse_sse(body: str) -> list[dict]:
    import json

    events = []
    for block in body.strip().split("\n\n"):
        if not block.strip():
            continue
        lines = block.splitlines()
        event_type = None
        data = None
        for line in lines:
            if line.startswith("event:"):
                event_type = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data = json.loads(line.split(":", 1)[1].strip())
        events.append({"event": event_type, "data": data})
    return events


async def test_streams_tokens_and_tool_calls_then_done(api, monkeypatch):
    global _shared_stream, _shared_error
    _shared_stream = _FakeStream([
        _FakeChunk(_FakeDelta(tool_calls=[_FakeToolCall("get_contract", '{"contract_id": "abc"}')])),
        _FakeChunk(_FakeDelta(content="The termination clause ")),
        _FakeChunk(_FakeDelta(content="says 30 days notice.")),
    ])
    _shared_error = None
    monkeypatch.setattr(chat_api.openai, "AsyncOpenAI", _FakeAsyncOpenAI)
    monkeypatch.setattr(settings, "HERMES_BASE_URL", "http://hermes/v1")

    await register(api)
    resp = await api.post("/chat/stream", json={"message": "What's the termination clause?"})
    assert resp.status_code == 200
    events = _parse_sse(resp.text)

    assert events[0]["event"] == "tool_call"
    assert events[0]["data"]["name"] == "get_contract"
    assert [e["data"]["text"] for e in events if e["event"] == "token"] == [
        "The termination clause ",
        "says 30 days notice.",
    ]
    assert events[-1]["event"] == "done"


async def test_hermes_failure_yields_typed_error_event(api, monkeypatch):
    global _shared_stream, _shared_error
    _shared_stream = None
    _shared_error = ConnectionError("hermes unreachable")
    monkeypatch.setattr(chat_api.openai, "AsyncOpenAI", _FakeAsyncOpenAI)
    monkeypatch.setattr(settings, "HERMES_BASE_URL", "http://hermes/v1")

    await register(api)
    resp = await api.post("/chat/stream", json={"message": "hi"})
    events = _parse_sse(resp.text)

    assert len(events) == 1
    assert events[0]["event"] == "error"
    assert "message" in events[0]["data"]


async def test_missing_hermes_config_yields_error_without_calling_hermes(api, monkeypatch):
    monkeypatch.setattr(settings, "HERMES_BASE_URL", "")

    await register(api)
    resp = await api.post("/chat/stream", json={"message": "hi"})
    events = _parse_sse(resp.text)

    assert len(events) == 1
    assert events[0]["event"] == "error"


async def test_unauthenticated_request_is_rejected(api):
    resp = await api.post("/chat/stream", json={"message": "hi"})
    assert resp.status_code == 401

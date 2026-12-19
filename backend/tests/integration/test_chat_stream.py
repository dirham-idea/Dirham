"""POST /chat/stream (FR-AI-10): the in-backend tool loop, SSE shaping and
error mapping. The LLM client is always stubbed — never a real model call —
but tools run for real against MongoDB, as the logged-in caller."""
import json

import openai
import pytest

from app.config import settings
from app.models.documentUploaded import ContractDocument
from app.models.organization import Membership, Organization, Role
from app.models.user import User
from app.services import chat_agent
from app.services.mcp_identity import McpIdentity
from tests.conftest import register


class _Obj:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def _content(text):
    return _Obj(choices=[_Obj(delta=_Obj(content=text, tool_calls=None))])


def _tool_call(index, name=None, arguments=None, call_id=None):
    call = _Obj(index=index, id=call_id, function=_Obj(name=name, arguments=arguments))
    return _Obj(choices=[_Obj(delta=_Obj(content=None, tool_calls=[call]))])


class _Stream:
    def __init__(self, chunks):
        self._chunks = list(chunks)

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self._chunks:
            raise StopAsyncIteration
        return self._chunks.pop(0)


class _FakeClient:
    """Plays one scripted stream per completions.create() call and records
    the messages each call was sent."""

    rounds: list = []
    calls: list = []
    error: Exception | None = None
    # base_urls that cannot be reached; `hosts` records each call's base_url.
    down: set = set()
    hosts: list = []

    def __init__(self, **kwargs):
        self.base_url = kwargs.get("base_url")
        self.chat = _Obj(completions=_Obj(create=self._create))

    async def _create(self, **kwargs):
        _FakeClient.hosts.append(self.base_url)
        if self.base_url in _FakeClient.down:
            raise openai.APIConnectionError(request=None)
        _FakeClient.calls.append(json.loads(json.dumps(kwargs["messages"], default=str)))
        if _FakeClient.error:
            raise _FakeClient.error
        return _Stream(_FakeClient.rounds.pop(0))


@pytest.fixture
def fake_llm(monkeypatch):
    _FakeClient.rounds, _FakeClient.calls, _FakeClient.error = [], [], None
    _FakeClient.down, _FakeClient.hosts = set(), []
    monkeypatch.setattr(chat_agent.openai, "AsyncOpenAI", _FakeClient)
    monkeypatch.setattr(settings, "LLM_PROVIDER", "brev")
    monkeypatch.setattr(settings, "BREV_LLM_BASE_URL", "http://brev/v1")
    monkeypatch.setattr(settings, "BREV_LLM_API_KEY", "test-key")
    return _FakeClient


def _parse_sse(body: str) -> list[dict]:
    events = []
    for block in body.strip().split("\n\n"):
        event_type, data = None, None
        for line in block.splitlines():
            if line.startswith("event:"):
                event_type = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data = json.loads(line.split(":", 1)[1].strip())
        events.append({"event": event_type, "data": data})
    return events


async def test_plain_answer_streams_tokens_then_done(api, fake_llm):
    fake_llm.rounds = [[_content("Bonjour, "), _content("comment puis-je aider ?")]]

    await register(api)
    resp = await api.post("/chat/stream", json={"message": "Salut"})
    assert resp.status_code == 200
    events = _parse_sse(resp.text)

    assert [e["data"]["text"] for e in events if e["event"] == "token"] == ["Bonjour, ", "comment puis-je aider ?"]
    assert events[-1]["event"] == "done"


async def test_tool_call_runs_as_caller_and_feeds_result_back(api, fake_llm):
    fake_llm.rounds = [
        # Streamed in fragments: name first, arguments in two pieces.
        [_tool_call(0, name="list_my_contracts", call_id="c1"), _tool_call(0, arguments="{"), _tool_call(0, arguments="}")],
        [_content("You have no contracts yet.")],
    ]

    await register(api)
    resp = await api.post("/chat/stream", json={"message": "What contracts do I have?"})
    events = _parse_sse(resp.text)

    assert events[0] == {"event": "tool_call", "data": {"name": "list_my_contracts", "arguments": "{}"}}
    assert events[-1]["event"] == "done"
    second_call = fake_llm.calls[1]
    assert second_call[-2]["tool_calls"][0]["id"] == "c1"
    assert second_call[-1]["role"] == "tool"
    assert json.loads(second_call[-1]["content"]) == {"result": []}


async def _org_with_contract(owner: User) -> ContractDocument:
    org = Organization(name="Acme", created_by=str(owner.id))
    await org.insert()
    await Membership(user_id=str(owner.id), org_id=str(org.id), role=Role.ADMIN).insert()
    contract = ContractDocument(
        file_name="nda.txt", file_id="f1", content="v1", org_id=str(org.id), created_by=str(owner.id),
    )
    await contract.insert()
    return contract


async def test_tool_never_returns_another_users_contract(db):
    owner = User(email="owner@example.com", hashed_password="x", full_name="Owner")
    outsider = User(email="outsider@example.com", hashed_password="x", full_name="Outsider")
    await owner.insert()
    await outsider.insert()
    contract = await _org_with_contract(owner)

    as_outsider = McpIdentity(user_id=str(outsider.id), email=outsider.email)
    result = await chat_agent.run_tool(as_outsider, "get_contract", json.dumps({"contract_id": str(contract.id)}))
    assert "result" not in result and "error" in result

    as_owner = McpIdentity(user_id=str(owner.id), email=owner.email)
    result = await chat_agent.run_tool(as_owner, "get_contract", json.dumps({"contract_id": str(contract.id)}))
    assert result["result"]["file_name"] == "nda.txt"


async def test_bad_tool_name_and_arguments_go_back_as_errors(db):
    identity = McpIdentity(user_id="000000000000000000000000", email="x@example.com")
    assert "error" in await chat_agent.run_tool(identity, "delete_everything", "{}")
    assert "error" in await chat_agent.run_tool(identity, "get_contract", "not json")
    assert "error" in await chat_agent.run_tool(identity, "get_contract", '{"wrong": 1}')


async def test_endless_tool_loop_ends_in_typed_error(api, fake_llm):
    fake_llm.rounds = [[_tool_call(0, name="list_my_contracts", arguments="{}")] for _ in range(chat_agent.MAX_TOOL_ROUNDS)]

    await register(api)
    events = _parse_sse((await api.post("/chat/stream", json={"message": "loop"})).text)

    assert events[-1]["event"] == "error"
    assert all(e["event"] != "done" for e in events)


async def test_unreachable_model_yields_unavailable_error(api, fake_llm):
    fake_llm.error = openai.APIConnectionError(request=None)

    await register(api)
    events = _parse_sse((await api.post("/chat/stream", json={"message": "hi"})).text)

    assert len(events) == 1
    assert events[0]["event"] == "error"
    assert "unreachable" in events[0]["data"]["message"]


async def test_unreachable_primary_falls_back_to_ollama(api, fake_llm, monkeypatch):
    monkeypatch.setattr(settings, "LLM_FALLBACK_PROVIDER", "ollama")
    monkeypatch.setattr(settings, "OLLAMA_BASE_URL", "http://ollama:11434")
    fake_llm.down = {"http://brev/v1"}
    fake_llm.rounds = [
        [_tool_call(0, name="list_my_contracts", arguments="{}", call_id="c1")],
        [_content("Aucun contrat.")],
    ]

    await register(api)
    events = _parse_sse((await api.post("/chat/stream", json={"message": "Mes contrats ?"})).text)

    assert [e["data"]["text"] for e in events if e["event"] == "token"] == ["Aucun contrat."]
    assert events[-1]["event"] == "done"
    # The dead primary is tried once; the second round goes straight to Ollama.
    assert fake_llm.hosts == ["http://brev/v1", "http://ollama:11434/v1", "http://ollama:11434/v1"]


async def test_no_fallback_configured_keeps_the_unreachable_error(api, fake_llm, monkeypatch):
    monkeypatch.setattr(settings, "LLM_FALLBACK_PROVIDER", "none")
    fake_llm.down = {"http://brev/v1"}

    await register(api)
    events = _parse_sse((await api.post("/chat/stream", json={"message": "hi"})).text)

    assert [e["event"] for e in events] == ["error"]
    assert "unreachable" in events[0]["data"]["message"]
    assert fake_llm.hosts == ["http://brev/v1"]


async def test_missing_provider_config_yields_error(api, monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "brev")
    monkeypatch.setattr(settings, "BREV_LLM_API_KEY", None)

    await register(api)
    events = _parse_sse((await api.post("/chat/stream", json={"message": "hi"})).text)

    assert [e["event"] for e in events] == ["error"]


async def test_unauthenticated_request_is_rejected(api):
    resp = await api.post("/chat/stream", json={"message": "hi"})
    assert resp.status_code == 401


async def test_law_answer_ends_with_its_citations_checked(api, fake_llm, monkeypatch):
    """FR-LAW-11: a citation of a returned article with its real words is
    verified; one of an article no tool returned is reported unverified."""
    from app.services import law_tools

    article = {
        "article_id": "DZ-LOI-18-07-art-7", "article": "7", "law_title": "Loi 18-07",
        "text_fr": "Le traitement ne peut être effectué qu'avec le consentement exprès de la personne concernée.",
        "text_ar": None,
    }

    async def fake_search_law(identity, query, **kw):
        return {"articles": [article]}

    monkeypatch.setitem(chat_agent.TOOL_FUNCTIONS, "search_law", fake_search_law)
    fake_llm.rounds = [
        [_tool_call(0, name="search_law", call_id="c1", arguments='{"query": "consentement"}')],
        [_content("L'article 7 de la loi 18-07 [[DZ-LOI-18-07-art-7: « qu'avec le consentement exprès de la personne concernée »]]"),
         _content(" et [[DZ-LOI-90-11-art-20]].")],
    ]

    await register(api)
    events = _parse_sse((await api.post("/chat/stream", json={"message": "Faut-il un consentement ?"})).text)

    assert [e["event"] for e in events][-2:] == ["citations", "done"]
    cites = events[-2]["data"]["citations"]
    assert [(c["id"], c["verified"]) for c in cites] == [("DZ-LOI-18-07-art-7", True), ("DZ-LOI-90-11-art-20", False)]
    assert cites[0]["source"]["law_title"] == "Loi 18-07"
    assert law_tools.NOT_COVERED  # the prompt's "not covered" wording exists
    tools_offered = {t["function"]["name"] for t in chat_agent.TOOLS}
    assert {"search_law", "get_law_article", "search_journal"} <= tools_offered


async def test_one_assistant_reaches_contracts_and_law(api, fake_llm, monkeypatch):
    """FR-LAW-17: one assistant offers the contract and law tools and keeps
    the conversation's history."""
    fake_llm.rounds = [
        [_tool_call(0, name="list_my_contracts", call_id="c1", arguments="{}")],
        [_content("Consultez un avocat.")],
    ]

    await register(api)
    resp = await api.post("/chat/stream", json={
        "message": "J'ai besoin d'un avocat",
        "history": [{"role": "user", "content": "Bonjour"}, {"role": "assistant", "content": "Bonjour !"}],
    })
    events = _parse_sse(resp.text)

    offered = {t["function"]["name"] for t in chat_agent.TOOLS}
    assert {"list_my_contracts", "get_contract", "search_clauses", "search_policies", "search_law",
            "get_law_article", "search_journal"} <= offered
    first_call = fake_llm.calls[0]
    assert [m["role"] for m in first_call] == ["system", "user", "assistant", "user"]
    tool_results = [json.loads(m["content"]) for m in fake_llm.calls[1] if m["role"] == "tool"]
    assert tool_results[0] == {"result": []}  # a new user has no contracts yet
    assert [e["event"] for e in events][-1] == "done"


async def test_citations_written_beside_a_tool_call_are_checked_too(api, fake_llm, monkeypatch):
    """The model may write its answer and call a tool in the same round; the
    whole text the user saw is checked, not only the last round's."""
    async def fake_search_law(identity, query, **kw):
        return {"articles": [{"article_id": "DZ-LOI-90-11-art-20", "article": "20", "law_title": "Loi 90-11",
                              "text_fr": "Durant la période d'essai la relation de travail peut être résiliée à tout moment.",
                              "text_ar": None}]}

    monkeypatch.setitem(chat_agent.TOOL_FUNCTIONS, "search_law", fake_search_law)
    fake_llm.rounds = [
        [_tool_call(0, name="search_law", call_id="c1", arguments='{"query": "essai"}')],
        [_content("[[DZ-LOI-90-11-art-20: « la relation de travail peut être résiliée à tout moment »]]"),
         _tool_call(0, name="get_law_article", call_id="c2", arguments='{"article_id": "DZ-LOI-90-11-art-20"}')],
        [_content("Voilà.")],
    ]
    await register(api)
    events = _parse_sse((await api.post("/chat/stream", json={"message": "essai ?"})).text)
    [cites] = [e["data"]["citations"] for e in events if e["event"] == "citations"]
    assert [(c["id"], c["verified"]) for c in cites] == [("DZ-LOI-90-11-art-20", True)]

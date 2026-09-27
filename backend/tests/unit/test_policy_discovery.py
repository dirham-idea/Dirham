"""Deterministic parts of web policy discovery (FR-POL-05); search, fetch
and the agent are stubbed at their boundaries."""
import pytest

from app.exceptions import LLMTimeout, LLMUnavailable, WebSearchUnavailable
from app.services import policy_discovery as pd
from app.services.policy_discovery import (
    DiscoveredClause,
    DiscoveredPolicies,
    DiscoveredPolicy,
    SearchHit,
    Source,
    rank_hits,
    verify_candidates,
)


def _hit(url: str) -> SearchHit:
    return SearchHit(url=url, title=url)


def test_rank_puts_official_hosts_first_and_keeps_search_order_otherwise():
    ranked = rank_hits([
        _hit("https://lawfirm.com/gdpr"),
        _hit("https://www.gesetze-im-internet.de/bdsg_2018/"),
        _hit("https://blog.example.org/privacy"),
        _hit("https://www.bfdi.bund.de/x"),
        _hit("https://www.justice.gov/opcl"),
    ])
    assert [h.url for h in ranked][:2] == ["https://www.gesetze-im-internet.de/bdsg_2018/", "https://www.justice.gov/opcl"]
    assert [h.url for h in ranked][2:] == ["https://lawfirm.com/gdpr", "https://blog.example.org/privacy", "https://www.bfdi.bund.de/x"]


def test_rank_does_not_treat_gov_lookalike_hosts_as_official():
    ranked = rank_hits([_hit("https://a.com/1"), _hit("https://govtech-blog.com/2")])
    assert [h.url for h in ranked] == ["https://a.com/1", "https://govtech-blog.com/2"]


def test_rank_drops_junk_hosts_duplicate_hosts_and_non_http_urls():
    ranked = rank_hits([
        _hit("https://www.youtube.com/watch?v=1"),
        _hit("https://site.com/a"),
        _hit("https://site.com/b"),
        _hit("ftp://files.gov/x"),
        _hit(""),
    ])
    assert [h.url for h in ranked] == ["https://site.com/a"]


def test_rank_caps_the_number_of_sources():
    ranked = rank_hits([_hit(f"https://s{i}.com") for i in range(20)])
    assert len(ranked) == pd.MAX_SOURCES


def test_search_raises_when_every_query_errors(monkeypatch):
    def boom(query):
        raise RuntimeError("202 Ratelimit")
    monkeypatch.setattr(pd, "_ddg_text", boom)
    with pytest.raises(WebSearchUnavailable):
        pd.search_sources("Data Protection", "Germany")


def test_search_with_no_results_is_an_empty_answer_not_an_error(monkeypatch):
    monkeypatch.setattr(pd, "_ddg_text", lambda q: [])
    assert pd.search_sources("Data Protection", "Germany") == []


def test_search_survives_one_failing_query(monkeypatch):
    calls = {"n": 0}

    def flaky(query):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("timeout")
        return [{"href": f"https://s{calls['n']}.gov/x", "title": "T", "body": "b"}]
    monkeypatch.setattr(pd, "_ddg_text", flaky)
    hits = pd.search_sources("Labor", "Qatar")
    assert [h.url for h in hits] == ["https://s2.gov/x", "https://s3.gov/x"]


def test_fetch_skips_unreadable_pages(monkeypatch):
    monkeypatch.setattr(pd, "_fetch_one", lambda h: None if "bad" in h.url else Source(h.url, h.title, "text"))
    sources = pd.fetch_sources([_hit("https://ok.com"), _hit("https://bad.com")])
    assert [s.url for s in sources] == ["https://ok.com"]
    assert pd.fetch_sources([]) == []


SOURCES = [Source(url="https://www.gesetze-im-internet.de/bdsg_2018/", title="BDSG", text="...")]


def _policy(source_url: str, clauses=None, name="BDSG") -> DiscoveredPolicy:
    if clauses is None:
        clauses = [DiscoveredClause(title="Lawful basis", text="Process data only with a lawful basis.")]
    return DiscoveredPolicy(name=name, description="Federal act.", source_url=source_url, clauses=clauses)


def test_verify_keeps_grounded_candidates_shaped_for_bulk_create():
    [c] = verify_candidates([_policy("https://WWW.gesetze-im-internet.de/bdsg_2018")], SOURCES, "Data Protection", "Germany")
    assert c["source_url"] == SOURCES[0].url  # the fetched URL, not the model's spelling
    assert c["source_title"] == "BDSG"
    assert c["country"] == "Germany" and c["policy_type"] == "Data Protection"
    assert c["clauses"] == [{"title": "Lawful basis", "text": "Process data only with a lawful basis."}]


def test_verify_drops_candidates_citing_unfetched_urls():
    assert verify_candidates([_policy("https://invented.example/law")], SOURCES, "Data Protection", "Germany") == []


def test_verify_drops_candidates_without_usable_clauses_or_name():
    empty = _policy(SOURCES[0].url, clauses=[DiscoveredClause(title=" ", text="x")])
    nameless = _policy(SOURCES[0].url, name="  ")
    assert verify_candidates([empty, nameless], SOURCES, "Data Protection", "Germany") == []


class _Agent:
    def __init__(self, result=None, error=None):
        self.result, self.error = result, error

    def run(self, prompt):
        if self.error:
            raise self.error
        return type("R", (), {"content": self.result})()


def test_draft_maps_agent_errors_to_typed_llm_errors(monkeypatch):
    monkeypatch.setattr(pd, "create_policy_discovery_agent", lambda: _Agent(error=TimeoutError("slow")))
    with pytest.raises(LLMTimeout):
        pd.draft_policies("Data Protection", "Germany", SOURCES)
    monkeypatch.setattr(pd, "create_policy_discovery_agent", lambda: _Agent(error=ConnectionError("down")))
    with pytest.raises(LLMUnavailable):
        pd.draft_policies("Data Protection", "Germany", SOURCES)


def test_draft_rejects_unstructured_output(monkeypatch):
    monkeypatch.setattr(pd, "create_policy_discovery_agent", lambda: _Agent(result="just some text"))
    with pytest.raises(Exception) as err:
        pd.draft_policies("Data Protection", "Germany", SOURCES)
    assert err.value.__class__.__name__ == "LLMInvalidOutput"


def test_draft_returns_the_structured_policies(monkeypatch):
    out = DiscoveredPolicies(policies=[_policy(SOURCES[0].url)])
    monkeypatch.setattr(pd, "create_policy_discovery_agent", lambda: _Agent(result=out))
    assert pd.draft_policies("Data Protection", "Germany", SOURCES) == out.policies


def test_discovery_agent_uses_brev_with_ollama_fallback(monkeypatch):
    # AGENTS.md: every agent goes through agent_model_kwargs, so a Brev outage
    # falls back to local Ollama instead of failing discovery outright.
    from app.config import settings
    from app.services import llm

    monkeypatch.setattr(settings, "LLM_PROVIDER", "brev")
    monkeypatch.setattr(settings, "LLM_FALLBACK_PROVIDER", "ollama")
    monkeypatch.setattr(settings, "BREV_LLM_BASE_URL", "http://brev.test/v1")
    monkeypatch.setattr(settings, "BREV_LLM_API_KEY", "test-key")
    monkeypatch.setattr(llm, "_probe_brev_reachable", lambda: True)

    agent = pd.create_policy_discovery_agent()

    assert agent.model.id == settings.BREV_LLM_MODEL
    assert agent.fallback_config is not None and agent.fallback_config.on_error

"""Clause → law domain routing (FR-FIELD-02/03, #49). The classifier is
stubbed: only the deterministic merge around it is tested."""
import pytest

from app.exceptions import LLMTimeout
from app.services import law_coordinator as lc
from app.services.law_coordinator import ClauseRouting, DomainScore
from app.services.law_domains import registry


REG = registry()
# conftest stubs the classifier for every test; the real one, for its own test.
_REAL_CLASSIFY = lc.classify


def _c(cid, text, heading=None):
    return {"clause_id": cid, "text": text, "heading": heading}


def _llm(cid, **scores):
    return ClauseRouting(clause_id=cid, domains=[DomainScore(slug=s, confidence=c) for s, c in scores.items()])


def _plan(clauses, llm, category=None, min_conf=0.6):
    return lc.merge(clauses, lc.deterministic_signals(clauses, REG), llm, REG, category, min_conf)


def _domains(plan, cid):
    return {e["domain"]: e["reason"] for e in plan["clauses"][cid]}


def test_a_law_reference_beats_the_model():
    clauses = [_c("1", "Conformément à la loi n° 90-11 relative aux relations de travail, le préavis est d'un mois.")]
    plan = _plan(clauses, [_llm("1", commercial=0.9)])
    assert _domains(plan, "1")["labor"] == "reference"
    assert plan["clauses"]["1"][1] == {"domain": "labor", "confidence": 1.0, "reason": "reference"}
    assert _domains(plan, "1")["commercial"] == "llm"  # the model adds, it never removes


def test_keywords_route_on_whole_words():
    clauses = [_c("1", "Le salarié bénéficie d'un congé annuel."), _c("2", "Prix: 100 DA, réglé à la livraison.")]
    plan = _plan(clauses, [_llm("1"), _llm("2", commercial=0.9)])
    assert _domains(plan, "1").get("labor") == "keyword"
    assert "labor" not in _domains(plan, "2")


def test_low_confidence_fans_out_to_every_candidate():
    clauses = [_c("7", "Les parties coopèrent de bonne foi.")]
    plan = _plan(clauses, [_llm("7", data=0.3)], category="Employment")
    assert _domains(plan, "7") == {"civil": "base", "data": "llm", "labor": "category"}
    assert plan["low_confidence_clauses"] == ["7"]


def test_confident_model_routes_only_where_it_says():
    clauses = [_c("2", "Les parties coopèrent.")]
    plan = _plan(clauses, [_llm("2", data=0.9, labor=0.2)], category="Employment")
    assert _domains(plan, "2") == {"civil": "base", "data": "llm"}
    assert plan["low_confidence_clauses"] == []


def test_base_domain_is_always_present_and_first():
    clauses = [_c("1", "x"), _c("2", "Le salarié...")]
    plan = _plan(clauses, [_llm("1", data=0.95), _llm("2")])
    for cid in ("1", "2"):
        assert plan["clauses"][cid][0] == {"domain": "civil", "confidence": 1.0, "reason": "base"}


def test_invalid_slugs_and_clause_ids_are_dropped():
    clauses = [_c("1", "x")]
    plan = _plan(clauses, [_llm("1", tax=0.99, data=0.9), _llm("99", labor=0.9)])
    assert set(_domains(plan, "1")) == {"civil", "data"}
    assert "99" not in plan["clauses"]
    assert plan["dropped"] == {"clause_ids": 1, "slugs": 1}


def test_all_unrouted_is_reported():
    clauses = [_c("1", "a"), _c("2", "b")]
    plan = _plan(clauses, [_llm("1"), _llm("2", civil=0.9)])
    assert plan["unrouted_clauses"] == ["1", "2"]
    assert all(_domains(plan, c) == {"civil": "base"} for c in ("1", "2"))


def test_a_clause_the_model_skipped_still_gets_its_signals_and_candidates():
    clauses = [_c("1", "Le salarié..."), _c("2", "neutre")]
    plan = _plan(clauses, [], category="Commercial")
    assert _domains(plan, "1")["labor"] == "keyword"
    assert _domains(plan, "2") == {"civil": "base", "commercial": "category"}
    assert "2" in plan["low_confidence_clauses"]


def test_router_failure_raises_never_a_base_only_plan(monkeypatch):
    def boom(clauses, reg):
        raise LLMTimeout()

    monkeypatch.setattr(lc, "classify", boom)
    with pytest.raises(LLMTimeout):
        lc.route_clauses([_c("1", "x")], None, REG)


def test_route_clauses_records_model_and_threshold(monkeypatch):
    monkeypatch.setattr(lc, "classify", lambda clauses, reg: ([_llm("1", data=0.9)], "qwen-test"))
    plan = lc.route_clauses([_c("1", "Les données personnelles sont protégées.")], None, REG)
    assert plan["model"] == "qwen-test" and plan["min_confidence"] == 0.6 and plan["version"] == lc.ROUTING_VERSION
    assert "data" in _domains(plan, "1")


def test_classify_maps_agent_errors_and_batches(monkeypatch):
    class _Agent:
        model = type("M", (), {"id": "m"})()

        def __init__(self):
            self.prompts = []

        def run(self, prompt):
            self.prompts.append(prompt)
            return type("R", (), {"content": lc.RoutingOutput(clauses=[])})()

    agent = _Agent()
    monkeypatch.setattr(lc, "create_routing_agent", lambda: agent)
    monkeypatch.setattr(lc, "classify", _REAL_CLASSIFY)
    big = [_c(str(i), "y" * 2000) for i in range(30)]
    out, model = lc.classify(big, REG)
    assert out == [] and model == "m" and len(agent.prompts) > 1
    assert all(len(p) < lc.BATCH_CHARS + 3000 for p in agent.prompts)

    class _Down(_Agent):
        def run(self, prompt):
            raise TimeoutError("slow")

    monkeypatch.setattr(lc, "create_routing_agent", lambda: _Down())
    with pytest.raises(LLMTimeout):
        lc.classify([_c("1", "x")], REG)

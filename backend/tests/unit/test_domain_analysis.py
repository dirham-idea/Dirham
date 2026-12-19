"""Per-domain law analysis (FR-FIELD-04/05, #50): ordering, scoping,
concurrency and merging, with law and agents stubbed."""
from types import SimpleNamespace

import pytest

from app.config import settings
from app.services import domain_analysis as da
from app.services.law_domains import registry
from app.services.law_retrieval import LawArticleContext, LawContext

REG = registry()
PLAN = {
    "1": [{"domain": "civil", "confidence": 1.0, "reason": "base"}, {"domain": "labor", "confidence": 0.9, "reason": "llm"}],
    "2": [{"domain": "civil", "confidence": 1.0, "reason": "base"}, {"domain": "data", "confidence": 0.8, "reason": "keyword"}],
    "3": [{"domain": "civil", "confidence": 1.0, "reason": "base"}],
}
CLAUSES = [SimpleNamespace(clause_id=c, heading=None, text=f"clause {c}") for c in ("1", "2", "3")]


def _art(aid, clause_ids):
    return LawArticleContext(article_id=aid, law_id="L", number=1, text_fr="t", text_ar=None, law_title="Loi",
                             jo_ref=None, source_url=None, review_status=None, score=0.9, role="retrieved",
                             clause_ids=clause_ids)


def test_order_is_specialists_by_registry_then_base_last():
    assert da.domain_order(PLAN, REG) == ["labor", "data", "civil"]


def test_each_domain_gets_only_its_routed_clauses_and_base_gets_all():
    assert [c.clause_id for c in da.clauses_for("labor", PLAN, CLAUSES, REG)] == ["1"]
    assert [c.clause_id for c in da.clauses_for("data", PLAN, CLAUSES, REG)] == ["2"]
    assert [c.clause_id for c in da.clauses_for("civil", PLAN, CLAUSES, REG)] == ["1", "2", "3"]


@pytest.mark.parametrize("provider, wanted, expected", [
    ("ollama", 4, 1), ("brev", 4, 4), ("openai-compatible", 2, 2), ("openai", 3, 1), ("brev", 0, 1),
])
def test_concurrency_is_one_except_on_vllm_providers(monkeypatch, provider, wanted, expected):
    monkeypatch.setattr(settings, "LLM_PROVIDER", provider)
    monkeypatch.setattr(settings, "LAW_DOMAIN_CONCURRENCY", wanted)
    assert da.effective_concurrency() == expected


async def test_ollama_with_concurrency_four_runs_one_domain_at_a_time(monkeypatch):
    import asyncio

    monkeypatch.setattr(settings, "LLM_PROVIDER", "ollama")
    monkeypatch.setattr(settings, "LAW_DOMAIN_CONCURRENCY", 4)
    running, peak = 0, 0

    async def fake_run(slug, clauses, all_clauses, **kw):
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0.01)
        running -= 1
        return da.DomainRun(slug=slug, clause_ids=[], status="done")

    monkeypatch.setattr(da, "run_domain", fake_run)
    plan = {**PLAN, "4": [{"domain": "commercial", "confidence": 0.9, "reason": "llm"}]}
    runs = await da.run_domains(da.domain_order(plan, REG), plan, CLAUSES, REG)
    assert peak == 1 and [r.slug for r in runs] == ["labor", "commercial", "data", "civil"]

    monkeypatch.setattr(settings, "LLM_PROVIDER", "brev")
    peak = 0
    await da.run_domains(da.domain_order(plan, REG), plan, CLAUSES, REG)
    assert peak == 3  # the specialists together; civil after them


def _run(slug, status="done", articles=(), rules=(), legal=(), error=None, skipped=None, failed_checks=()):
    law = LawContext(jurisdiction="DZ", articles=list(articles), skipped=skipped)
    r = da.DomainRun(slug=slug, clause_ids=[], status=status, law=law, rule_findings=list(rules),
                     legal_findings=list(legal), error=error, failed_checks=list(failed_checks))
    r.reasoning = {"status": "done", "suppletive_downgraded": 1} if status == "done" else {}
    r.checklist = {"status": "done"} if status == "done" else {}
    return r


def _f(source, clause, article, verdict=None):
    return {"source": source, "finding_type": "legal_risk", "legal_verdict": verdict,
            "affected_clauses": [{"clause_id": clause}], "law_references": [{"article_id": article}]}


def test_merge_keeps_done_domains_and_turns_failed_ones_into_failed_checks():
    labor = _run("labor", articles=[_art("A1", ["1"])], legal=[_f("legal_reasoning_agent", "1", "A1", "void")])
    data = _run("data", status="failed", error="model down", legal=[_f("legal_reasoning_agent", "2", "A9")])
    civil = _run("civil", articles=[_art("A1", ["3"]), _art("A2", ["3"])], rules=[_f("rule_engine", "3", "A2")])
    out = da.merge_runs([labor, data, civil], REG, "DZ")
    assert [a.article_id for a in out["law"].articles] == ["A1", "A2"]
    assert out["law"].articles[0].clause_ids == ["1", "3"]
    assert [f["affected_clauses"][0]["clause_id"] for f in out["legal"]["findings"]] == ["1"]  # data's left out
    assert out["legal"]["failed_checks"] == ["Personal data protection: model down"]
    assert out["legal"]["reasoning"]["suppletive_downgraded"] == 2
    assert set(out["legal"]["reasoning"]["domains"]) == {"labor", "civil"}
    assert len(out["rule_findings"]) == 1 and out["law"].skipped is None


def test_merge_drops_the_same_finding_from_two_domains():
    same = _f("rule_engine", "1", "A1")
    out = da.merge_runs([_run("labor", rules=[dict(same)]), _run("civil", rules=[dict(same)])], REG, "DZ")
    assert len(out["rule_findings"]) == 1


def test_merge_with_no_law_anywhere_says_why():
    out = da.merge_runs([_run("civil", skipped="no DZ law is imported yet")], REG, "DZ")
    assert out["law"].skipped == "no DZ law is imported yet" and out["law"].failed is False
    assert out["legal"]["reasoning"]["status"] == "done"


async def test_run_domain_scopes_retrieval_and_tags_findings(monkeypatch):
    seen = {}

    async def resolve(clauses, qdrant, factory, domains=None, category=None, coverage=None):
        seen.update(domains=domains, clauses=[c.clause_id for c in clauses])
        return LawContext(jurisdiction="DZ", articles=[_art("A1", ["1"])])

    monkeypatch.setattr(da, "run_legal_reasoning", lambda c, law: ([_f("legal_reasoning_agent", "1", "A1")], {"status": "done"}, []))
    monkeypatch.setattr(da, "run_checklist", lambda c, law: ([], {"status": "skipped", "reason": "none"}, []))
    run = await da.run_domain("labor", CLAUSES[:1], CLAUSES, resolve=resolve, qdrant=None, graph_driver_factory=None,
                              category=None, coverage=SimpleNamespace(kind="covered"))
    assert seen == {"domains": ["labor"], "clauses": ["1"]}
    assert run.status == "done" and run.findings[0]["law_domain"] == "labor"
    assert run.findings[0]["finding_id"].startswith("labor:")


async def test_run_domain_runs_reasoning_and_checklist_side_by_side(monkeypatch):
    # Each review waits for the other to start: run one after the other,
    # the barrier times out and the domain fails.
    import threading

    barrier = threading.Barrier(2, timeout=5)

    async def resolve(*a, **k):
        return LawContext(jurisdiction="DZ", articles=[_art("A1", ["1"])])

    def reasoning(c, law):
        barrier.wait()
        return [_f("legal_reasoning_agent", "1", "A1")], {"status": "done"}, []

    def checklist(c, law):
        barrier.wait()
        return [_f("law_checklist", "1", "A1")], {"status": "done"}, ["Checklist: y"]

    monkeypatch.setattr(da, "run_legal_reasoning", reasoning)
    monkeypatch.setattr(da, "run_checklist", checklist)
    run = await da.run_domain("labor", CLAUSES[:1], CLAUSES, resolve=resolve, qdrant=None, graph_driver_factory=None,
                              category=None, coverage=SimpleNamespace(kind="covered"))
    assert run.status == "done" and run.exception is None
    assert [f["source"] for f in run.legal_findings] == ["legal_reasoning_agent", "law_checklist"]
    assert run.failed_checks == ["Checklist: y"]


async def test_run_domain_failure_is_recorded_not_raised(monkeypatch):
    async def resolve(*a, **k):
        return LawContext(jurisdiction="DZ", articles=[_art("A1", ["1"])])

    monkeypatch.setattr(da, "run_legal_reasoning", lambda c, law: ([], {"status": "failed", "error": "timed out"}, ["Legal reasoning: x"]))
    monkeypatch.setattr(da, "run_checklist", lambda c, law: ([], {"status": "done"}, []))
    run = await da.run_domain("labor", CLAUSES, CLAUSES, resolve=resolve, qdrant=None, graph_driver_factory=None,
                              category=None, coverage=SimpleNamespace(kind="covered"))
    assert run.status == "failed" and run.error == "timed out" and run.exception is None

    async def boom(*a, **k):
        raise RuntimeError("qdrant down")

    run = await da.run_domain("labor", CLAUSES, CLAUSES, resolve=boom, qdrant=None, graph_driver_factory=None,
                              category=None, coverage=SimpleNamespace(kind="covered"))
    assert run.status == "failed" and isinstance(run.exception, RuntimeError)

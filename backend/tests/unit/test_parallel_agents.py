"""Agents of one check run at once where the LLM server batches requests
(Brev, hosted APIs) and one at a time on a local Ollama, with the same
result either way. Agents are stubbed at their boundary (no LLM)."""
import threading
import time

import pytest

from app.config import settings
from app.services import compliance_check as cc
from app.services import llm


@pytest.mark.parametrize("provider,calls,jobs", [("ollama", 1, 1), ("brev", 4, 3), ("openai", 4, 3)])
def test_parallelism_is_automatic_per_provider(monkeypatch, provider, calls, jobs):
    monkeypatch.setattr(settings, "LLM_PROVIDER", provider)
    monkeypatch.setattr(settings, "LLM_PARALLEL_CALLS", 0)
    monkeypatch.setattr(settings, "COMPLIANCE_JOB_CONCURRENCY", 0)
    assert llm.llm_parallel_calls() == calls
    assert llm.compliance_job_concurrency() == jobs


def test_parallelism_can_be_set(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "ollama")
    monkeypatch.setattr(settings, "LLM_PARALLEL_CALLS", 3)
    monkeypatch.setattr(settings, "COMPLIANCE_JOB_CONCURRENCY", 2)
    assert llm.llm_parallel_calls() == 3 and llm.compliance_job_concurrency() == 2


CLAUSES = [cc.ClauseWithCompliance(clause_id="1", text="Le prix est payable à 30 jours.", level=0)]


def _tracking_agents(monkeypatch, tariff_delay=0.0):
    state = {"now": 0, "max": 0}
    lock = threading.Lock()

    def agent(delay):
        def run(*a, **k):
            with lock:
                state["now"] += 1
                state["max"] = max(state["max"], state["now"])
            time.sleep(0.15 + delay)
            with lock:
                state["now"] -= 1
            return {"findings": []}
        return run

    monkeypatch.setattr(cc, "check_compliance_risks", agent(0.0))
    monkeypatch.setattr(cc, "check_tariff_risks", agent(tariff_delay))
    return state


def test_agents_overlap_on_a_batching_server(monkeypatch):
    monkeypatch.setattr(cc, "llm_parallel_calls", lambda: 4)
    state = _tracking_agents(monkeypatch)
    r = cc.check_compliance(clauses=CLAUSES, contract_id="c1")
    assert state["max"] == 2
    assert r.failed_checks == []


def test_agents_run_one_at_a_time_on_a_local_ollama(monkeypatch):
    monkeypatch.setattr(cc, "llm_parallel_calls", lambda: 1)
    state = _tracking_agents(monkeypatch)
    r = cc.check_compliance(clauses=CLAUSES, contract_id="c1")
    assert state["max"] == 1
    assert r.failed_checks == []


def test_the_result_order_does_not_depend_on_which_agent_finishes_first(monkeypatch):
    monkeypatch.setattr(cc, "llm_parallel_calls", lambda: 4)
    # The compliance agent is the slower one here, so the tariff agent ends first.
    monkeypatch.setattr(cc, "check_compliance_risks", lambda *a, **k: (time.sleep(0.2), {"findings": []})[1])
    monkeypatch.setattr(cc, "check_tariff_risks", lambda *a, **k: {"findings": []})
    r = cc.check_compliance(clauses=CLAUSES, contract_id="c1")
    assert r.agents_used == [cc.AnalysisSource.COMPLIANCE_AGENT, cc.AnalysisSource.TARIFF_AGENT]


def test_a_failed_agent_is_still_a_failed_check_when_they_run_together(monkeypatch):
    monkeypatch.setattr(cc, "llm_parallel_calls", lambda: 4)
    monkeypatch.setattr(cc, "check_compliance_risks", lambda *a, **k: {"findings": []})
    monkeypatch.setattr(cc, "check_tariff_risks", lambda *a, **k: {"findings": [], "error": "boom"})
    r = cc.check_compliance(clauses=CLAUSES, contract_id="c1")
    assert r.agents_used == [cc.AnalysisSource.COMPLIANCE_AGENT]
    assert r.failed_checks == ["Tariff: boom"] and r.recommendation != "APPROVE"

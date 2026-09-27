"""D-2 / NFR-01: a broken or failed compliance specialist must never look
like a passing (compliance_score=1.0) or empty-but-clean check. Mocked at
the agent boundary — no Ollama call, per AGENTS.md."""

from unittest.mock import MagicMock

import pytest

from app.exceptions import LLMUnavailable
from app.services import compliance_check as cc


def _fake_response(content: str):
    response = MagicMock()
    response.content = content
    return response


def test_run_specialist_agent_returns_error_not_fake_score_on_exception():
    agent = MagicMock()
    agent.name = "ComplianceChecker"
    agent.run.side_effect = ConnectionError("ollama unreachable")

    result = cc._run_specialist_agent(agent, clauses=[], contract_id="c1", source=cc.AnalysisSource.COMPLIANCE_AGENT)

    assert result["compliance_score"] is None
    assert result["findings"] == []
    assert "error" in result


def test_run_specialist_agent_declined_output_is_not_fake_compliant():
    agent = MagicMock()
    agent.name = "ComplianceChecker"
    agent.run.return_value = _fake_response("Unable to check this contract")

    result = cc._run_specialist_agent(agent, clauses=[], contract_id="c1", source=cc.AnalysisSource.COMPLIANCE_AGENT)

    assert result["compliance_score"] is None


def test_run_specialist_agent_still_returns_real_score_on_success():
    agent = MagicMock()
    agent.name = "ComplianceChecker"
    agent.run.return_value = _fake_response('{"findings": [], "compliance_score": 0.8}')

    result = cc._run_specialist_agent(agent, clauses=[], contract_id="c1", source=cc.AnalysisSource.COMPLIANCE_AGENT)

    assert result["compliance_score"] == 0.8
    assert "error" not in result


def test_check_compliance_excludes_failed_agent_from_score(monkeypatch):
    monkeypatch.setattr(
        cc,
        "check_compliance_risks",
        lambda clauses, contract_id, policy_context=None: {"findings": [], "compliance_score": 0.8},
    )
    monkeypatch.setattr(
        cc,
        "check_tariff_risks",
        lambda clauses, contract_id, policy_context=None: {"findings": [], "compliance_score": None, "error": "boom"},
    )

    clauses = [cc.ClauseWithCompliance(clause_id="1", text="Some clause text", level=0)]
    result = cc.check_compliance(clauses=clauses, contract_id="c1")

    # Only the successful agent's score counts — the failed one is neither
    # averaged in as a fake 1.0 nor silently dropped without a trace.
    assert result.metrics.overall_score == 0.8
    assert result.agents_used == [cc.AnalysisSource.COMPLIANCE_AGENT]
    assert len(result.failed_checks) == 1
    assert "boom" in result.failed_checks[0]
    # A partial result must never be eligible for approval, even though the
    # successful agent alone scored well above the 0.9 APPROVE threshold.
    assert result.recommendation == "REVIEW_REQUIRED"


def test_check_compliance_raises_when_selected_policy_context_is_empty(monkeypatch):
    # policy_ids given, but retrieval found nothing — running the agents
    # anyway would silently check against no policies at all (D-1).
    monkeypatch.setattr(cc, "_resolve_policy_context", lambda policy_ids, clauses: "")

    clauses = [cc.ClauseWithCompliance(clause_id="1", text="Some clause text", level=0)]
    with pytest.raises(LLMUnavailable):
        cc.check_compliance(clauses=clauses, contract_id="c1", policy_ids=["policy-1"])

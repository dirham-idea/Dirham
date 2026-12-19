"""D-2 / NFR-01: a broken or failed compliance specialist must never look
like a passing or empty-but-clean check, and the score comes from the
findings, never from the agents (#44). Mocked at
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

    assert result["findings"] == []
    assert "error" in result


def test_run_specialist_agent_declined_output_is_not_fake_compliant():
    agent = MagicMock()
    agent.name = "ComplianceChecker"
    agent.run.return_value = _fake_response("Unable to check this contract")

    result = cc._run_specialist_agent(agent, clauses=[], contract_id="c1", source=cc.AnalysisSource.COMPLIANCE_AGENT)

    assert "error" in result


def test_run_specialist_agent_returns_findings_on_success():
    agent = MagicMock()
    agent.name = "ComplianceChecker"
    agent.run.return_value = _fake_response('{"findings": []}')

    result = cc._run_specialist_agent(agent, clauses=[], contract_id="c1", source=cc.AnalysisSource.COMPLIANCE_AGENT)

    assert result == {"findings": []}


@pytest.mark.parametrize("output", ['{"compliance_score": 0.9}', '[]', '{"findings": "none"}'])
def test_run_specialist_agent_without_a_findings_list_is_an_error(output):
    agent = MagicMock()
    agent.name = "ComplianceChecker"
    agent.run.return_value = _fake_response(output)

    result = cc._run_specialist_agent(agent, clauses=[], contract_id="c1", source=cc.AnalysisSource.COMPLIANCE_AGENT)

    assert result["findings"] == [] and "error" in result


def test_check_compliance_reports_failed_agent_and_blocks_approve(monkeypatch):
    monkeypatch.setattr(
        cc,
        "check_compliance_risks",
        lambda clauses, contract_id, policy_context=None, law_context=None: {"findings": []},
    )
    monkeypatch.setattr(
        cc,
        "check_tariff_risks",
        lambda clauses, contract_id, policy_context=None, law_context=None: {"findings": [], "error": "boom"},
    )

    clauses = [cc.ClauseWithCompliance(clause_id="1", text="Some clause text", level=0)]
    result = cc.check_compliance(clauses=clauses, contract_id="c1")

    # The failed agent is not silently dropped: it's a failed check, and
    # the result says it is partial.
    assert result.agents_used == [cc.AnalysisSource.COMPLIANCE_AGENT]
    assert len(result.failed_checks) == 1
    assert "boom" in result.failed_checks[0]
    # A partial result must never be eligible for approval, even though the
    # agent that ran found nothing.
    assert result.recommendation == "REVIEW_REQUIRED"
    assert "this result is partial" in result.executive_summary


def test_check_compliance_raises_when_selected_policy_context_is_empty(monkeypatch):
    # policy_ids given, but retrieval found nothing — running the agents
    # anyway would silently check against no policies at all (D-1).
    clauses = [cc.ClauseWithCompliance(clause_id="1", text="Some clause text", level=0)]
    with pytest.raises(LLMUnavailable):
        cc.check_compliance(clauses=clauses, contract_id="c1", policy_ids=["policy-1"], policy_context="")


def test_selected_policies_that_match_nothing_run_the_check_and_say_so(monkeypatch):
    # The search ran over indexed policies and none applies (a labor policy
    # on a lease): the law check still runs, and the summary says so.
    monkeypatch.setattr(cc, "check_compliance_risks", lambda *a, **k: {"findings": [_cited_finding()]})
    monkeypatch.setattr(cc, "check_tariff_risks", lambda *a, **k: {"findings": []})
    ctx = cc.PolicyContext("", [], no_match=True)
    r = cc.check_compliance(clauses=[_clause()], contract_id="c1", policy_ids=["p1", "p2"], policy_context=ctx)
    assert r.policy_check["no_relevant_clauses"] is True
    assert r.findings[0].policy_violations == []  # a policy the model named is not one it was given
    assert "None of the 2 selected policies has a clause that applies to this contract" in r.executive_summary
    assert "No company policy was selected" not in r.executive_summary


def test_selected_policies_never_indexed_still_fail_the_check():
    with pytest.raises(LLMUnavailable):
        cc.check_compliance(clauses=[_clause()], contract_id="c1", policy_ids=["p1"],
                            policy_context=cc.PolicyContext("", [], no_match=False))


def _clause():
    return cc.ClauseWithCompliance(clause_id="1", text="Some clause text", level=0)


def _clean_agents(monkeypatch):
    for name in ("check_compliance_risks", "check_tariff_risks"):
        monkeypatch.setattr(cc, name, lambda *a, **k: {"findings": []})


def test_law_context_reaches_both_agents(monkeypatch):
    seen = []
    for name in ("check_compliance_risks", "check_tariff_risks"):
        monkeypatch.setattr(cc, name, lambda clauses, cid, pc, lc, _n=name: seen.append((_n, lc)) or {"findings": []})
    cc.check_compliance(clauses=[_clause()], contract_id="c1", law_context="[Law article_id=X]")
    assert sorted(seen) == [("check_compliance_risks", "[Law article_id=X]"), ("check_tariff_risks", "[Law article_id=X]")]


def test_law_not_imported_is_said_in_the_summary_without_failing(monkeypatch):
    _clean_agents(monkeypatch)
    r = cc.check_compliance(clauses=[_clause()], contract_id="c1", law_skipped="no DZ law is imported yet")
    assert "Law was not checked: no DZ law is imported yet." in r.executive_summary
    assert r.failed_checks == []


def test_law_check_that_could_not_run_is_a_failed_check_and_blocks_approve(monkeypatch):
    _clean_agents(monkeypatch)
    r = cc.check_compliance(clauses=[_clause()], contract_id="c1", law_skipped="the law graph is unavailable", law_failed=True)
    assert r.failed_checks == ["law check: the law graph is unavailable"]
    assert r.recommendation == "REVIEW_REQUIRED"


def test_rule_findings_are_added_and_block_approve(monkeypatch):
    from types import SimpleNamespace

    from app.services.rule_engine import LawLimit, evaluate_law_limits

    _clean_agents(monkeypatch)
    limit = LawLimit(article_id="DZ-LOI-18-07-art-35", law_title="Loi 18-07", number=35, topic="data.rectification_delay",
                     max=10, unit="day", quote="dix (10) jours")
    rules = evaluate_law_limits([SimpleNamespace(clause_id="1", heading=None, text="rectification sous 30 jours")], [limit])
    r = cc.check_compliance(clauses=[_clause()], contract_id="c1", rule_findings=rules)
    assert [f.source for f in r.findings] == [cc.AnalysisSource.RULE_ENGINE]
    assert r.metrics.high_count == 1 and r.required_actions == ["Rectification delay exceeds the legal maximum"]
    assert r.recommendation == "REVIEW_REQUIRED"  # the agents found nothing
    assert "1 clause(s) exceed a limit set by law." in r.executive_summary
    assert "highly compliant" not in r.executive_summary
    assert r.law_check["rule_findings"] == 1


def test_unverifiable_agent_citations_are_removed_and_reported(monkeypatch):
    from app.services.law_retrieval import LawArticleContext, LawContext

    finding = {
        "finding_id": "COMP-001", "finding_type": "legal_risk", "domain": "legal", "severity": "medium",
        "impact": "moderate", "confidence_score": 0.7, "title": "t", "description": "d",
        "affected_clauses": [{"clause_id": "1"}], "source": "compliance_agent",
        "law_references": [{"article_id": "DZ-LOI-18-07-art-44", "quote": "words the article never says"}],
    }
    monkeypatch.setattr(cc, "check_compliance_risks", lambda *a, **k: {"findings": [finding]})
    monkeypatch.setattr(cc, "check_tariff_risks", lambda *a, **k: {"findings": []})
    law = LawContext(jurisdiction="DZ", articles=[LawArticleContext(
        article_id="DZ-LOI-18-07-art-44", law_id="DZ-LOI-18-07", number=44, text_fr="Le responsable ne peut transférer",
        text_ar=None, law_title=None, jo_ref=None, source_url=None, review_status="draft", score=1, role="retrieved",
        clause_ids=["1"])])
    r = cc.check_compliance(clauses=[_clause()], contract_id="c1", law_context="block", law=law)
    (f,) = r.findings
    assert f.law_references == [] and f.uncited
    assert r.law_check["citations"]["dropped"] == 1 and r.law_check["citations"]["uncited"] == ["COMP-001"]
    assert r.law_check["articles"] == 1 and r.law_check["jurisdiction"] == "DZ"
    assert "1 law citation(s) could not be verified and were removed" in r.executive_summary


def _finding(fid, severity, confidence=0.9):
    return {
        "finding_id": fid, "finding_type": "red_flag", "domain": "legal", "severity": severity,
        "impact": "severe", "confidence_score": confidence, "title": f"t{fid}", "description": "d",
        "affected_clauses": [{"clause_id": "1"}], "source": "compliance_agent",
    }


def test_three_critical_findings_never_score_green_or_approve(monkeypatch):
    # The issue's example: the agents used to report 0.92 next to three
    # critical findings, and Derham showed 92 %, "Minimal risk", APPROVE.
    findings = [_finding(f"COMP-00{i}", "critical") for i in (1, 2, 3)]
    monkeypatch.setattr(cc, "check_compliance_risks", lambda *a, **k: {"findings": findings, "compliance_score": 0.92})
    monkeypatch.setattr(cc, "check_tariff_risks", lambda *a, **k: {"findings": [], "compliance_score": 0.92})
    r = cc.check_compliance(clauses=[_clause()], contract_id="c1")
    assert r.metrics.overall_score == 0.0
    assert r.metrics.score_version == 1
    assert r.recommendation == "REVIEW_REQUIRED"
    assert "inimal risk" not in r.executive_summary and "3 critical" in r.executive_summary


def test_no_findings_from_both_agents_scores_one_and_approves(monkeypatch):
    _clean_agents(monkeypatch)
    r = cc.check_compliance(clauses=[_clause()], contract_id="c1")
    assert (r.metrics.overall_score, r.recommendation) == (1.0, "APPROVE")
    assert r.executive_summary.startswith("No compliance issues were found by the 2 check(s) that ran.")


def test_same_findings_give_the_same_score(monkeypatch):
    findings = [_finding("COMP-001", "medium", 0.5), _finding("COMP-002", "low", 1.0)]
    monkeypatch.setattr(cc, "check_compliance_risks", lambda *a, **k: {"findings": [dict(f) for f in findings]})
    monkeypatch.setattr(cc, "check_tariff_risks", lambda *a, **k: {"findings": []})
    scores = {cc.check_compliance(clauses=[_clause()], contract_id="c1").metrics.overall_score for _ in range(3)}
    assert scores == {0.93}


def test_agents_are_not_asked_to_score():
    for build in (cc.create_compliance_agent, cc.create_tariff_agent, cc.create_risk_review_agent):
        text = " ".join(build().instructions)
        assert "compliance_score" not in text and "compliance score" not in text.lower()


def _cited_finding():
    f = _finding("COMP-001", "medium", 0.5)
    f["policy_violations"] = [{"policy_name": "Invented Policy", "requirement": "r"}]
    return f


def test_without_selected_policies_the_agents_search_no_knowledge_base():
    for build in (cc.create_compliance_agent, cc.create_tariff_agent):
        agent = build()
        assert agent.knowledge is None and not agent.search_knowledge


def test_without_selected_policies_policy_citations_are_removed_and_said(monkeypatch):
    monkeypatch.setattr(cc, "check_compliance_risks", lambda *a, **k: {"findings": [_cited_finding()]})
    monkeypatch.setattr(cc, "check_tariff_risks", lambda *a, **k: {"findings": []})
    r = cc.check_compliance(clauses=[_clause()], contract_id="c1")
    (f,) = r.findings
    assert f.policy_violations == []  # the finding itself is kept
    assert r.policy_check["selected"] == 0 and r.policy_check["citations_removed"] == 1
    assert "No company policy was selected" in r.executive_summary
    assert "1 policy citation(s) were removed" in r.executive_summary


def test_with_selected_policies_a_given_policy_is_kept(monkeypatch):
    f = _cited_finding()
    f["policy_violations"] = [{"policy_name": " liability ", "policy_clause_id": "cap", "requirement": "r"}]
    monkeypatch.setattr(cc, "check_compliance_risks", lambda *a, **k: {"findings": [f]})
    monkeypatch.setattr(cc, "check_tariff_risks", lambda *a, **k: {"findings": []})
    ctx = "[Policy: Liability | cap | Finance - DZ | for contract clause(s) 1] Cap: Liability capped at 50%"
    r = cc.check_compliance(clauses=[_clause()], contract_id="c1", policy_ids=["p1"], policy_context=ctx)
    (ref,) = r.findings[0].policy_violations
    assert (ref.policy_name, ref.policy_clause_title) == ("Liability", "Cap")
    assert r.findings[0].sourced is None
    assert r.policy_check["citation_checks"]["removed_policy"] == 0
    assert "No company policy was selected" not in r.executive_summary


def test_with_selected_policies_an_invented_policy_is_removed_and_unsourced(monkeypatch):
    monkeypatch.setattr(cc, "check_compliance_risks", lambda *a, **k: {"findings": [_cited_finding()]})
    monkeypatch.setattr(cc, "check_tariff_risks", lambda *a, **k: {"findings": []})
    ctx = "[Policy: Liability | cap | Finance - DZ | for contract clause(s) 1] Cap: Liability capped at 50%"
    r = cc.check_compliance(clauses=[_clause()], contract_id="c1", policy_ids=["p1"], policy_context=ctx)
    assert r.findings[0].policy_violations == [] and r.findings[0].sourced is False
    assert r.policy_check["citation_checks"] == {"removed_policy": 1, "removed_clause": 0, "removed_excerpt": 0, "unsourced_findings": 1}
    assert "1 finding(s) are AI observations" in r.executive_summary


def test_nothing_grounded_checked_never_recommends_approve(monkeypatch):
    _clean_agents(monkeypatch)
    r = cc.check_compliance(clauses=[_clause()], contract_id="c1", law_skipped="no DZ law is imported yet")
    assert r.recommendation == "REVIEW_REQUIRED"


def test_a_finding_quoting_a_whole_long_clause_is_kept_with_a_shortened_excerpt():
    long_text = "Le Prestataire peut utiliser les données personnelles des clients du Client à ses propres fins " * 4
    data = {"affected_clauses": [{"clause_id": 3, "excerpt": long_text}]}
    clause = cc._sanitize_finding_data(data)["affected_clauses"][0]
    assert clause["clause_id"] == "3"
    assert len(clause["excerpt"]) <= cc.EXCERPT_MAX_CHARS and clause["excerpt"].endswith("…")
    assert long_text.startswith(clause["excerpt"][:-1])
    cc.AffectedClause(**clause)  # valid now: the finding is no longer dropped


def test_a_short_excerpt_is_left_as_it_is():
    data = {"affected_clauses": [{"clause_id": "1", "excerpt": "Le prix est payable à 30 jours."}]}
    assert cc._sanitize_finding_data(data)["affected_clauses"][0]["excerpt"] == "Le prix est payable à 30 jours."

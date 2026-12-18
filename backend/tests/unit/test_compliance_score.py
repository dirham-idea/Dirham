"""#44: the score, recommendation and summary come from the findings."""

from types import SimpleNamespace

import pytest

from app.services.compliance_score import (
    CRITICAL_CAP,
    SeverityCounts,
    count_severities,
    recommend,
    score_findings,
    summarize,
)


def _f(severity, confidence=1.0):
    return SimpleNamespace(severity=severity, confidence_score=confidence)


def test_no_findings_scores_one_and_can_be_approved():
    assert score_findings([]) == 1.0
    counts = count_severities([])
    assert recommend(1.0, counts, failed_checks=0, rule_findings=0) == "APPROVE"
    assert summarize(counts, agents_run=2) == "No compliance issues were found by the 2 check(s) that ran."


def test_one_critical_finding_is_never_green_and_never_approved():
    findings = [_f("critical", 0.1)]  # tiny penalty, but critical
    score = score_findings(findings)
    assert score == CRITICAL_CAP
    counts = count_severities(findings)
    assert recommend(score, counts, failed_checks=0, rule_findings=0) == "REVIEW_REQUIRED"
    summary = summarize(counts, agents_run=2)
    assert "1 critical" in summary and "inimal" not in summary


def test_three_critical_findings_score_low_whatever_the_agents_thought():
    assert score_findings([_f("critical")] * 3) == 0.0


def test_many_low_findings_lower_the_score_and_block_approve():
    findings = [_f("low")] * 5
    score = score_findings(findings)
    assert score == pytest.approx(0.85)
    counts = count_severities(findings)
    assert recommend(score, counts, failed_checks=0, rule_findings=0) == "REVIEW_REQUIRED"
    assert summarize(counts, agents_run=2) == (
        "Contract has 5 finding(s) (0 medium, 5 low, 0 informational) and no critical or high severity issue."
    )


def test_a_few_low_findings_still_allow_approve():
    findings = [_f("low"), _f("info")]
    assert recommend(score_findings(findings), count_severities(findings), failed_checks=0, rule_findings=0) == "APPROVE"


def test_confidence_weights_the_penalty():
    assert score_findings([_f("high", 0.5)]) == pytest.approx(0.9)
    assert score_findings([_f("high", 1.0)]) == pytest.approx(0.8)


def test_a_high_finding_blocks_approve_even_with_a_green_score():
    findings = [_f("high", 0.2)]
    score = score_findings(findings)
    assert score >= 0.9
    assert recommend(score, count_severities(findings), failed_checks=0, rule_findings=0) == "REVIEW_REQUIRED"


@pytest.mark.parametrize("failed, rules", [(1, 0), (0, 1)])
def test_a_failed_check_or_a_legal_limit_blocks_approve(failed, rules):
    assert recommend(1.0, SeverityCounts(), failed_checks=failed, rule_findings=rules) == "REVIEW_REQUIRED"


def test_enum_severities_are_counted():
    from app.services.compliance_check import Severity

    counts = count_severities([_f(Severity.CRITICAL), _f(Severity.MEDIUM), _f(Severity.MEDIUM)])
    assert (counts.critical, counts.medium, counts.total, counts.blocking) == (1, 2, 3, 1)

"""Numeric law limits in services/rule_engine.py (#26, FR-LAW-07)."""
from types import SimpleNamespace

from app.services.compliance_check import ComplianceFinding
from app.services.rule_engine import LawLimit, evaluate_law_limits, parse_durations

# A stand-in for Loi 90-11's trial-period article: it is not in the library
# yet (#42), so this limit is test data only, never shipped as law.
TRIAL = LawLimit(article_id="DZ-TEST-art-18", law_title="Test law", number=18, topic="employment.trial_period",
                 max=6, unit="month", quote="ne peut excéder six (6) mois", exceptions=["12 months for highly qualified posts"])
# Loi 18-07 art. 35, as seeded
RECTIFY = LawLimit(article_id="DZ-LOI-18-07-art-35", law_title="Loi 18-07", number=35, topic="data.rectification_delay",
                   max=10, unit="day", quote="dans un délai de dix (10) jours de sa saisine")


def _clause(text, cid="c1"):
    return SimpleNamespace(clause_id=cid, heading="Clause", text=text)


def test_parses_digits_words_and_both_in_three_languages():
    got = [(d.value, d.unit) for t in [
        "La période d'essai est fixée à huit (8) mois.", "a trial period of 6 months",
        "trente jours", "فترة التجربة ستة (6) أشهر", "لمدة 2 سنوات", "deux semaines",
    ] for d in parse_durations(t)]
    assert got == [(8, "month"), (6, "month"), (30, "day"), (6, "month"), (2, "year"), (2, "week")]
    assert parse_durations("the 3 parties agree") == []


def test_trial_period_over_the_limit_is_a_cited_high_finding():
    (f,) = evaluate_law_limits([_clause("Le salarié est soumis à une période d'essai de huit (8) mois.")], [TRIAL])
    finding = ComplianceFinding(**f)  # valid as stored
    assert finding.source == "rule_engine" and finding.severity == "high" and finding.domain == "legal"
    assert finding.title == "Trial period exceeds the legal maximum"
    assert [(r.article_id, r.quote) for r in finding.law_references] == [("DZ-TEST-art-18", "ne peut excéder six (6) mois")]
    assert "huit (8) mois" in finding.description and "6 month(s)" in finding.description
    assert "12 months for highly qualified posts" in finding.description
    assert finding.affected_clauses[0].clause_id == "c1"


def test_within_the_limit_or_off_topic_is_no_finding():
    assert evaluate_law_limits([_clause("période d'essai de trois (3) mois")], [TRIAL]) == []
    assert evaluate_law_limits([_clause("période d'essai de six (6) mois")], [TRIAL]) == []  # equal is allowed
    assert evaluate_law_limits([_clause("Le loyer est payable sous huit (8) mois.")], [TRIAL]) == []


def test_arabic_and_english_clauses_and_unit_conversion():
    assert len(evaluate_law_limits([_clause("تحدد فترة التجربة بثمانية (8) أشهر")], [TRIAL])) == 1
    assert len(evaluate_law_limits([_clause("The trial period is 200 days.")], [TRIAL])) == 1  # 200 d > 6 x 30
    assert evaluate_law_limits([_clause("The trial period is 150 days.")], [TRIAL]) == []


def test_rectification_delay_from_loi_18_07():
    clauses = [_clause("Le sous-traitant procède à toute rectification dans un délai de trente (30) jours.", "c3"),
               _clause("Toute demande de rectification est traitée sous 5 jours.", "c4")]
    (f,) = evaluate_law_limits(clauses, [RECTIFY])
    assert f["affected_clauses"][0]["clause_id"] == "c3" and f["law_references"][0]["article_id"] == "DZ-LOI-18-07-art-35"


def test_minimum_limits_and_one_finding_per_clause_and_limit():
    notice = LawLimit(article_id="DZ-TEST-art-2", law_title=None, number=2, topic="employment.notice_period",
                      min=1, unit="month", quote="préavis d'un mois au moins")
    (f,) = evaluate_law_limits([_clause("Un préavis de 15 jours, ou de 10 jours en cas de faute.")], [notice])
    assert f["title"] == "Notice period is below the legal minimum" and "DZ-TEST-art-2, article 2" in f["description"]


def test_unknown_topic_is_ignored():
    odd = LawLimit(article_id="x", law_title=None, number=1, topic="unknown.topic", max=1, unit="day", quote="q")
    assert evaluate_law_limits([_clause("unknown topic 30 jours")], [odd]) == []

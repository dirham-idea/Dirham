"""FR-REV-05/06 (#79): decision and requirement rules, and which decisions
follow into the next version."""
from app.models.owner_feedback import DecisionKind, FindingDecision
from app.services.owner_feedback import annotate_round, carry_plan, decision_error, fact_keys, requirement_error


def test_dismissing_decisions_need_a_reason():
    assert decision_error(DecisionKind.ACCEPTABLE, None)
    assert decision_error(DecisionKind.FALSE_POSITIVE, "   ")
    assert decision_error(DecisionKind.FALSE_POSITIVE, "Covered by the annex.") is None
    assert decision_error(DecisionKind.MUST_FIX, None) is None
    assert decision_error(DecisionKind.NEGOTIATE, None) is None
    assert decision_error(DecisionKind.MUST_FIX, "x" * 1001)


def test_requirement_targets_one_known_clause_or_one_topic():
    ids = ["1", "2"]
    assert requirement_error("1", None, "Six months at most.", None, ids) is None
    assert requirement_error(None, "trial period", "Six months at most.", None, ids) is None
    assert requirement_error(None, None, "Six months at most.", None, ids)
    assert requirement_error("1", "trial", "Six months at most.", None, ids)
    assert requirement_error("9", None, "Six months at most.", None, ids)
    assert requirement_error("1", None, "  ", None, ids)
    assert requirement_error("1", None, "x" * 301, None, ids)


def test_requirement_bound_uses_known_fact_keys():
    key = sorted(fact_keys())[0]
    assert requirement_error("1", None, "Bounded.", key, ["1"]) is None
    assert requirement_error("1", None, "Bounded.", "not_a_fact", ["1"])


def _decision(fp, kind=DecisionKind.FALSE_POSITIVE):
    return FindingDecision.model_construct(
        contract_id="c", version=1, fingerprint=fp, decision=kind, author_id="u", author_name="Amina",
        justification="Covered.", carried_from_version=None,
    )


def test_only_carried_findings_keep_their_decision():
    findings = [
        {"status": "carried", "fingerprint": "a", "previous_fingerprint": "a"},
        {"status": "persisting", "fingerprint": "b2", "previous_fingerprint": "b"},
        {"status": "regression", "fingerprint": "c"},
    ]
    decisions = {"a": _decision("a"), "b": _decision("b"), "c": _decision("c")}
    plan = carry_plan(findings, decisions)
    assert [f["fingerprint"] for f, _ in plan] == ["a"]

    annotate_round(findings, decisions)
    assert findings[0]["decision_carried"] is True and findings[0]["previous_decision"] == "false_positive"
    assert findings[1]["decision_carried"] is False and findings[1]["previous_decision_by"] == "Amina"
    assert findings[2]["previous_decision"] == "false_positive"  # dismissed earlier, back

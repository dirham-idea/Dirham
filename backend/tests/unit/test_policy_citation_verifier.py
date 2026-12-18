"""FR-COMP-08 (#17): policy citations are kept only when the check was given
that policy (and clause), on contract clauses that exist."""
from app.services import compliance_check as cc
from app.services.policy_citation_verifier import (
    PolicyEntry,
    entries_from_context,
    excerpt_in,
    verify_policy_citations,
)

ENTRIES = [PolicyEntry("Liability", "cap", "Cap"), PolicyEntry("Payment", "term", "Term")]
CLAUSES = [{"clause_id": "1", "text": "The supplier's liability is unlimited in all cases."},
           {"clause_id": "2", "text": "Payment within 120 days."}]


def finding(refs=(), clauses=({"clause_id": "1"},), source="compliance_agent", law=()):
    return cc.ComplianceFinding(
        finding_id="COMP-001", finding_type="policy_violation", domain="legal", severity="high", impact="severe",
        confidence_score=0.8, title="t", description="d", affected_clauses=list(clauses),
        policy_violations=list(refs), law_references=list(law), source=source,
    )


def ref(name, clause_id=None):
    return {"policy_name": name, "requirement": "r", "policy_clause_id": clause_id}


def test_invented_policy_name_is_removed():
    f = finding([ref("Invented"), ref("liability  ", "cap")])
    checks = verify_policy_citations([f], ENTRIES, CLAUSES, policy_scoped=True)
    assert [r.policy_name for r in f.policy_violations] == ["Liability"]
    assert f.policy_violations[0].policy_clause_title == "Cap"
    assert checks.removed_policy == 1 and f.sourced is None


def test_policy_clause_of_another_policy_is_removed():
    f = finding([ref("Liability", "term")])
    checks = verify_policy_citations([f], ENTRIES, CLAUSES, policy_scoped=True)
    assert f.policy_violations == [] and checks.removed_policy == 1
    assert checks.removals[0] == {"finding_id": "COMP-001", "kind": "policy", "reason": "policy clause term not given for that policy"}


def test_unknown_contract_clause_is_removed_and_ids_normalized():
    f = finding([ref("Liability")], clauses=[{"clause_id": "Clause 1"}, {"clause_id": "9"}])
    checks = verify_policy_citations([f], ENTRIES, CLAUSES, policy_scoped=True)
    assert [c.clause_id for c in f.affected_clauses] == ["1"] and checks.removed_clause == 1


def test_non_verbatim_excerpt_is_dropped_but_a_shortened_one_is_kept():
    bad = finding([ref("Liability")], clauses=[{"clause_id": "1", "excerpt": "liability is capped"}])
    good = finding([ref("Liability")], clauses=[{"clause_id": "1", "excerpt": "The supplier's LIABILITY … all cases"}])
    checks = verify_policy_citations([bad, good], ENTRIES, CLAUSES, policy_scoped=True)
    assert bad.affected_clauses[0].excerpt is None and good.affected_clauses[0].excerpt
    assert checks.removed_excerpt == 1


def test_finding_without_a_valid_citation_becomes_unsourced():
    f = finding([ref("Invented")])
    checks = verify_policy_citations([f], ENTRIES, CLAUSES, policy_scoped=True)
    assert f.sourced is False and checks.unsourced_findings == 1


def test_law_grounded_or_rule_findings_are_not_unsourced():
    law = finding(law=[{"article_id": "DZ-1", "quote": "q"}])
    rule = finding(source="rule_engine")
    checks = verify_policy_citations([law, rule], ENTRIES, CLAUSES, policy_scoped=True)
    assert law.sourced is None and rule.sourced is None and checks.unsourced_findings == 0


def test_without_a_policy_scope_nothing_is_marked_unsourced():
    f = finding()
    verify_policy_citations([f], [], CLAUSES, policy_scoped=False)
    assert f.sourced is None


def test_entries_are_read_back_from_a_plain_context_string():
    text = "[Policy: Data | Retention | dp-1 | Privacy - DZ | for contract clause(s) 3] Keep: five years"
    assert [(e.name, e.clause_id, e.title) for e in entries_from_context(text)] == [("Data | Retention", "dp-1", "Keep")]
    assert entries_from_context("") == []


def test_excerpt_needs_some_text():
    assert not excerpt_in("…", "anything")
    assert excerpt_in("120 days", CLAUSES[1]["text"])

"""FR-REV-03/04 (#78): deterministic reconciliation of two analyses."""
from app.services.round_reconciliation import (
    ADDED, CARRIED, MODIFIED, NEEDS_REVIEW, NEW, PERSISTING, REGRESSION, REMOVED, RESOLVED, UNCHANGED,
    fingerprint, match_clauses, reconcile,
)
from app.services.versioning import clauses_snapshot

T = 0.6


def snap(*clauses):
    return [s.model_dump() for s in clauses_snapshot([{"clause_id": cid, "heading": h, "text": t} for cid, h, t in clauses])]


def finding(fid, clause_ids, article="DZ-LOI-90-11-art-18", ftype="policy_violation", domain="labor", **extra):
    return {
        "finding_id": fid, "finding_type": ftype, "domain": domain, "severity": "high", "title": fid,
        "affected_clauses": [{"clause_id": c} for c in clause_ids],
        "law_references": [{"article_id": article}] if article else [], **extra,
    }


V1 = snap(
    ("1", "Trial", "The trial period is twelve months."),
    ("2", "Hours", "Weekly working hours are forty."),
    ("3", "Notice", "Either party may terminate with one month notice."),
)


def by_status(result):
    return {f.status: f for f in result.findings}


def test_untouched_clause_finding_is_carried():
    r = reconcile([finding("A", ["2"])], V1, [finding("B", ["2"])], V1, threshold=T)
    f = by_status(r)[CARRIED]
    assert f.previous_finding_id == "A" and f.finding_id == "B"


def test_fixed_clause_finding_gone_is_resolved():
    v2 = snap(
        ("1", "Trial", "The trial period is six months."),
        ("2", "Hours", "Weekly working hours are forty."),
        ("3", "Notice", "Either party may terminate with one month notice."),
    )
    r = reconcile([finding("A", ["1"], addressed_in_version=2)], V1, [], v2, threshold=T)
    f = by_status(r)[RESOLVED]
    assert f.previous_finding_id == "A" and f.addressed_in_version == 2


def test_changed_clause_finding_still_there_is_persisting():
    v2 = snap(("1", "Trial", "The trial period is eleven months."), *[(c["clause_id"], c["heading"], c["text"]) for c in V1[1:]])
    r = reconcile([finding("A", ["1"], addressed_in_version=2)], V1, [finding("Z", ["1"])], v2, threshold=T)
    f = by_status(r)[PERSISTING]
    assert f.previous_finding_id == "A" and "still reports" in f.reason


def test_new_finding_is_new():
    r = reconcile([], V1, [finding("N", ["3"])], V1, threshold=T)
    assert by_status(r)[NEW].finding_id == "N"


def test_finding_back_after_resolution_is_regression():
    old = finding("A", ["1"])
    fp = fingerprint(old, V1)
    r = reconcile([], V1, [finding("A2", ["1"])], V1, threshold=T, earlier_resolved=[fp])
    assert by_status(r)[REGRESSION].finding_id == "A2"


def test_finding_not_reported_on_unchanged_clause_needs_review():
    r = reconcile([finding("A", ["2"])], V1, [], V1, threshold=T)
    assert by_status(r)[NEEDS_REVIEW].previous_finding_id == "A"


def test_renumbered_clauses_still_match():
    v2 = snap(
        ("0", "Preamble", "Between the parties named below."),
        ("2", "Trial", "The trial period is twelve months."),
        ("3", "Hours", "Weekly working hours are forty."),
        ("4", "Notice", "Either party may terminate with one month notice."),
    )
    changes = {(c.kind, c.from_clause_id, c.to_clause_id) for c in match_clauses(V1, v2, T)}
    assert (UNCHANGED, "1", "2") in changes and (UNCHANGED, "3", "4") in changes
    assert (ADDED, None, "0") in changes
    r = reconcile([finding("A", ["1"])], V1, [finding("B", ["2"])], v2, threshold=T)
    assert by_status(r)[CARRIED].previous_finding_id == "A"


def test_whitespace_and_case_only_edit_is_unchanged():
    v2 = snap(("1", "Trial", "the  trial period   is TWELVE months."), *[(c["clause_id"], c["heading"], c["text"]) for c in V1[1:]])
    kinds = {c.from_clause_id: c.kind for c in match_clauses(V1, v2, T)}
    assert kinds["1"] == UNCHANGED
    r = reconcile([finding("A", ["1"])], V1, [finding("B", ["1"])], v2, threshold=T)
    assert by_status(r)[CARRIED]


def test_removed_clause():
    v2 = V1[:2]
    changes = match_clauses(V1, v2, T)
    removed = [c for c in changes if c.kind == REMOVED]
    assert [c.from_clause_id for c in removed] == ["3"] and removed[0].before.startswith("Either party")
    r = reconcile([finding("A", ["3"])], V1, [], v2, threshold=T)
    assert by_status(r)[RESOLVED].previous_finding_id == "A"


def test_unrequested_change_detected_next_to_a_requested_one():
    v2 = snap(
        ("1", "Trial", "The trial period is six months."),          # fixes finding A: requested
        ("2", "Hours", "Weekly working hours are forty-eight."),   # nobody asked
        ("3", "Notice", "Either party may terminate with one month notice."),
    )
    r = reconcile([finding("A", ["1"])], V1, [], v2, threshold=T)
    modified = {c.from_clause_id for c in r.clause_changes if c.kind == MODIFIED}
    assert modified == {"1", "2"}
    assert [(c.from_clause_id, c.before, c.after) for c in r.unrequested_changes] == [
        ("2", "Weekly working hours are forty.", "Weekly working hours are forty-eight.")
    ]


def test_change_targeted_by_a_requirement_is_requested():
    v2 = snap(
        ("1", "Trial", "The trial period is twelve months."),
        ("2", "Hours", "Weekly working hours are thirty-five."),
        ("3", "Notice", "Either party may terminate with one month notice."),
    )
    r = reconcile([], V1, [], v2, threshold=T, requirement_clause_ids=["2"])
    assert r.unrequested_changes == []


def test_fingerprint_ignores_finding_id_and_depends_on_citation_and_type():
    a, b = finding("COMP-001", ["1"]), finding("COMP-007", ["1"])
    assert fingerprint(a, V1) == fingerprint(b, V1)
    assert fingerprint(a, V1) != fingerprint(finding("X", ["1"], article="DZ-LOI-90-11-art-19"), V1)
    assert fingerprint(a, V1) != fingerprint(finding("X", ["1"], ftype="missing_clause"), V1)


def test_clauseless_findings_match_on_what_they_cite():
    prev = [finding("M", [], ftype="missing_clause")]
    r = reconcile(prev, V1, [finding("M2", [], ftype="missing_clause")], V1, threshold=T)
    assert by_status(r)[CARRIED].previous_finding_id == "M"


def test_counts():
    r = reconcile([finding("A", ["2"]), finding("B", ["3"])], V1, [finding("A2", ["2"])], V1, threshold=T)
    assert r.counts() == {CARRIED: 1, NEEDS_REVIEW: 1}


def test_enum_members_and_their_values_fingerprint_alike():
    from app.services.compliance_check import ComplianceDomain, FindingType
    raw = finding("A", ["1"], ftype="weak_provision", domain="legal")
    enums = {**raw, "finding_type": FindingType.WEAK_PROVISION, "domain": ComplianceDomain.LEGAL}
    assert fingerprint(raw, V1) == fingerprint(enums, V1)

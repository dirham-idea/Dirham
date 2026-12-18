"""The law risk aggregator (FR-FIELD-06, #51): deterministic merge,
arbitration, coverage and per-domain results; the summary agent stubbed."""
import pytest

from app.exceptions import LLMTimeout
from app.services import law_aggregator as la


def _f(fid, domain, clause, article, verdict="void", severity="high", source="legal_reasoning_agent", **extra):
    return {"finding_id": fid, "law_domain": domain, "law_domains": [domain], "source": source,
            "legal_verdict": verdict, "severity": severity, "finding_type": "legal_risk", "title": fid,
            "affected_clauses": [{"clause_id": clause}], "law_references": [{"article_id": article, "quote": "q"}], **extra}


RUNS = {
    "labor": {"status": "done", "clause_ids": ["1", "2"], "articles": 3},
    "civil": {"status": "done", "clause_ids": ["1", "2", "3"], "articles": 4},
}


def _agg(findings, runs=RUNS, natures=None, allowed=(), **kw):
    return la.aggregate(findings, runs, natures=natures or {}, allowed=list(allowed), **kw)


def test_duplicates_across_domains_become_one_finding_listing_every_domain():
    r = _agg([_f("labor:1", "labor", "1", "A1", severity="medium"), _f("civil:1", "civil", "1", "A1", severity="high")])
    (f,) = r["findings"]
    assert f["law_domains"] == ["labor", "civil"] and f["severity"] == "high"
    assert f["merged_from"] == ["labor:1", "civil:1"] and r["merged"] == 1 and r["conflicts"] == []


def test_imperative_article_prevails_over_one_that_is_not():
    natures = {"A1": "imperative", "A2": None}
    r = _agg([_f("civil:1", "civil", "1", "A2", verdict="void", severity="high"),
              _f("labor:1", "labor", "1", "A1", verdict="reducible_by_judge", severity="medium")], natures=natures)
    assert [f["finding_id"] for f in r["findings"]] == ["labor:1"]
    (c,) = r["conflicts"]
    assert c["resolution"] == {"kept": "labor:1", "verdict": "reducible_by_judge", "rule": "imperative_over_suppletive"}
    assert {s["finding_id"] for s in c["verdicts"]} == {"civil:1", "labor:1"}


def test_higher_severity_wins_otherwise():
    r = _agg([_f("civil:1", "civil", "1", "A2", verdict="reducible_by_judge", severity="medium"),
              _f("labor:1", "labor", "1", "A1", verdict="void", severity="high")])
    assert [f["finding_id"] for f in r["findings"]] == ["labor:1"]
    assert r["conflicts"][0]["resolution"]["rule"] == "higher_severity"


def test_a_violation_against_an_allowed_departure_is_a_visible_conflict():
    natures = {"A1": "imperative", "S9": "suppletive"}
    allowed = [{"clause_id": "2", "article_id": "S9", "domain": "civil"}]
    r = _agg([_f("labor:2", "labor", "2", "A1")], natures=natures, allowed=allowed)
    (f,) = r["findings"]
    assert f["finding_id"] == "labor:2" and f["conflicts"][0]["against"][0]["verdict"] == "deviation_allowed"
    (c,) = r["conflicts"]
    assert c["domains"] == ["labor", "civil"] and c["resolution"]["rule"] == "imperative_over_suppletive"


def test_an_allowed_departure_alone_is_not_a_conflict():
    r = _agg([], allowed=[{"clause_id": "2", "article_id": "S9", "domain": "civil"}])
    assert r["conflicts"] == [] and r["findings"] == []


def test_failed_and_uncovered_domains_are_never_clean():
    runs = {
        "labor": {"status": "failed", "error": "model down", "clause_ids": ["1"]},
        "data": {"status": "done", "skipped": "no DZ law is imported yet", "clause_ids": ["2"]},
        "civil": {"status": "done", "clause_ids": ["1", "2"]},
    }
    r = _agg([], runs=runs)
    assert r["domains"]["labor"]["coverage"] == "failed" and r["domains"]["labor"]["clean"] is None
    assert r["domains"]["data"]["coverage"] == "not_covered" and r["domains"]["data"]["clean"] is None
    assert r["domains"]["civil"] == {**r["domains"]["civil"], "coverage": "covered", "clean": True}
    assert r["coverage"] == "failed"


def test_partial_law_coverage_marks_every_checked_domain_partial():
    r = _agg([], law_coverage="partial", law_coverage_reason="French law governs")
    assert {d["coverage"] for d in r["domains"].values()} == {"partial"} and r["coverage"] == "partial"


def test_results_are_per_domain_and_no_averaged_score_is_emitted():
    r = _agg([_f("labor:1", "labor", "1", "A1"), _f("civil:3", "civil", "3", "A3", verdict="missing_mandatory"),
              _f("civil:2", "civil", "2", "A4", source="rule_engine", verdict=None, severity="high")])
    assert r["domains"]["labor"]["by_verdict"] == {"void": 1}
    assert r["domains"]["civil"]["by_verdict"] == {"missing_mandatory": 1, "limit_exceeded": 1}
    flat = repr(r)
    assert "score" not in flat


def test_policy_findings_are_not_aggregated_and_fixes_are_proposals():
    policy = {"finding_id": "P1", "source": "compliance_agent", "affected_clauses": [{"clause_id": "1"}]}
    r = _agg([policy, _f("labor:1", "labor", "1", "A1", proposed_text="La période d'essai est de six mois.")])
    (f,) = r["findings"]
    assert f["fix"] == {"proposed_text": "La période d'essai est de six mois.", "apply_via": "clause_rewrite"}


def test_stale_domain_is_said():
    r = _agg([], runs={"civil": {"status": "done", "stale": True}})
    assert r["domains"]["civil"]["coverage"] == "stale" and r["domains"]["civil"]["clean"] is None


def test_summary_failure_maps_to_a_typed_error(monkeypatch):
    class _Agent:
        def __init__(self, **kw):
            pass

        def run(self, prompt):
            raise TimeoutError("slow")

    monkeypatch.setattr(la, "Agent", _Agent)
    monkeypatch.setattr(la, "agent_model_kwargs", lambda role, reasoning: {})
    with pytest.raises(LLMTimeout):
        la.summarize(_agg([_f("labor:1", "labor", "1", "A1")]))

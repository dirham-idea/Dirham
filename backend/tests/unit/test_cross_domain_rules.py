"""Cross-domain rules (FR-FIELD-07, #52): pack validation and deterministic
evaluation over verified facts."""
import pytest
from pydantic import ValidationError

from app.services import cross_domain_rules as cdr

LIBRARY = {
    "DZ-LOI-90-11-art-2": {"fr": "sont considérés travailleurs salariés toutes personnes qui fournissent un travail "
                                 "manuel ou intellectuel moyennant rémunération dans le cadre de l’organisation", "ar": None},
    "DZ-CC-art-549": {"fr": "Le contrat d’entreprise est le contrat par lequel l’une des parties s’oblige à exécuter un ouvrage", "ar": None},
}

RULE = {
    "id": "requalification_employment", "title": "Risk of requalification", "description": "d",
    "domains": ["commercial", "labor"], "severity": "high", "verdict": "requalification_risk",
    "triggers": {"categories": ["Commercial"], "keywords": {"fr": ["horaires"]}},
    "condition": {"mode": "weighted", "threshold": 3, "indicators": [
        {"fact": "SubordinationFacts.works_under_direction", "weight": 2},
        {"fact": "SubordinationFacts.imposed_working_hours", "weight": 1},
        {"fact": "SubordinationFacts.fixed_periodic_pay", "weight": 1},
    ]},
    "articles": [
        {"article_id": "DZ-LOI-90-11-art-2", "domain": "labor",
         "quote": "travail manuel ou intellectuel moyennant rémunération dans le cadre de l’organisation"},
        {"article_id": "DZ-CC-art-549", "domain": "commercial",
         "quote": "l’une des parties s’oblige à exécuter un ouvrage"},
    ],
}


def _pack(**rule):
    return cdr.validate_pack(cdr.CrossPack(jurisdiction="DZ", rules=[{**RULE, **rule}]), LIBRARY)


def _found(value, clause):
    return {"value": value, "status": "found", "clause_id": clause, "source_quote": "q"}


FACTS = {"status": "done", "facts": {"SubordinationFacts": {
    "works_under_direction": _found(True, "4"),
    "imposed_working_hours": _found(True, "5"),
    "fixed_periodic_pay": {"value": None, "status": "absent", "clause_id": None, "source_quote": None},
}}}


def test_indicators_present_raise_the_risk_with_both_domains_articles():
    (risk,) = cdr.risks(FACTS, _pack().rules, LIBRARY)
    assert risk["source"] == "cross_domain_rule" and risk["law_domains"] == ["commercial", "labor"]
    assert [r["article_id"] for r in risk["law_references"]] == ["DZ-LOI-90-11-art-2", "DZ-CC-art-549"]
    assert risk["cross_domain"]["article_domains"] == {"DZ-LOI-90-11-art-2": "labor", "DZ-CC-art-549": "commercial"}
    assert [c["clause_id"] for c in risk["affected_clauses"]] == ["4", "5"]
    assert risk["cross_domain"]["score"] == 3


def test_an_unclear_fact_never_satisfies_an_indicator():
    facts = {"status": "done", "facts": {"SubordinationFacts": {
        "works_under_direction": {"value": True, "status": "unclear", "clause_id": "4", "source_quote": "q"},
        "imposed_working_hours": _found(True, "5"),
        "fixed_periodic_pay": _found(True, "6"),
    }}}
    assert cdr.risks(facts, _pack().rules, LIBRARY) == []


def test_mode_all_needs_every_indicator():
    pack = _pack(condition={"mode": "all", "indicators": RULE["condition"]["indicators"]})
    assert cdr.risks(FACTS, pack.rules, LIBRARY) == []


def test_failed_facts_raise_nothing():
    assert cdr.risks({"status": "failed", "error": "down"}, _pack().rules, LIBRARY) == []
    assert cdr.risks(None, _pack().rules, LIBRARY) == []


def test_a_citation_no_longer_in_the_library_is_dropped_and_none_left_raises_nothing():
    pack = _pack().rules
    (risk,) = cdr.risks(FACTS, pack, {"DZ-LOI-90-11-art-2": LIBRARY["DZ-LOI-90-11-art-2"]})
    assert [r["article_id"] for r in risk["law_references"]] == ["DZ-LOI-90-11-art-2"]
    assert cdr.risks(FACTS, pack, {}) == []


def test_pack_rejects_an_unknown_fact():
    with pytest.raises(ValidationError, match="unknown fact"):
        _pack(condition={"mode": "all", "indicators": [{"fact": "SubordinationFacts.badge_color"}]})


def test_pack_rejects_an_unknown_article_and_a_quote_not_in_it():
    with pytest.raises(ValueError, match="unknown article"):
        _pack(articles=[{"article_id": "DZ-LOI-99-99-art-1", "domain": "labor", "quote": "x" * 30}])
    with pytest.raises(ValueError, match="not in its official text"):
        _pack(articles=[{"article_id": "DZ-LOI-90-11-art-2", "domain": "labor", "quote": "une phrase qui n'est pas dans la loi"}])


def test_pack_rejects_unknown_domains_and_unreviewed_reviewers():
    with pytest.raises(ValueError, match="unknown domains"):
        _pack(domains=["commercial", "tax"])
    with pytest.raises(ValueError, match="reviewed_by"):
        _pack(review={"status": "reviewed"})


def test_triggers_add_the_rule_facts_on_category_or_words():
    pack = _pack().rules
    assert cdr.triggered_schemas("Commercial", [], pack) == ["SubordinationFacts"]
    assert cdr.triggered_schemas(None, ["Les horaires sont fixés par le client."], pack) == ["SubordinationFacts"]
    assert cdr.triggered_schemas("Employment", ["Le salaire est versé."], pack) == []


def test_the_repo_pack_is_valid_against_the_law_library():
    pack = cdr.load_pack(cdr.CROSS_DIR / "dz.yaml")
    assert [r.id for r in pack.rules] == ["requalification_employment"]
    assert all(r.review.status == "draft" for r in pack.rules)

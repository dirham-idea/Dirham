"""FR-COMP-09 (#18): coverage, code checks and user-set values."""
from app.services.jurisdictions import (
    contract_codes,
    coverage_gaps,
    covered_codes,
    merge_extracted,
    to_code,
    verify_codes,
)


def found(value):
    return {"value": value, "status": "found", "clause_id": "1", "source_quote": "q"}


VALUES = {
    "governing_law": found("DZ"),
    "parties": found([{"name": "Batimed", "country": "DZ"}, {"name": "Siemens AG", "country": "DE"}]),
    "place_of_performance": found("FR"),
    "forum": found({"type": "arbitration", "seat": "Geneva", "country": "CH"}),
}


def test_codes_from_names_and_codes():
    assert to_code("Algeria") == "DZ" and to_code("de") == "DE" and to_code("European Union") == "EU"
    assert to_code("Global") is None and to_code("") is None


def test_contract_codes_have_no_repeats_and_skip_the_forum():
    values = {**VALUES, "parties": found([{"name": "A", "country": "DZ"}, {"name": "B", "country": "DZ"}])}
    assert contract_codes(values) == ["DZ", "FR"]  # forum CH not counted


def test_eu_policy_covers_france_and_germany_without_double_counting():
    assert covered_codes(["European Union", "France"]) >= {"FR", "DE", "EU"}
    assert coverage_gaps(VALUES, ["European Union"]) == ["DZ"]
    assert coverage_gaps(VALUES, ["Algeria", "European Union", "Germany"]) == []


def test_global_policy_covers_nothing():
    assert coverage_gaps(VALUES, ["Global"]) == ["DZ", "DE", "FR"]


def test_absent_or_unclear_entries_are_not_counted():
    values = {"governing_law": {"value": None, "status": "absent"}, "place_of_performance": {"value": None, "status": "unclear"}}
    assert coverage_gaps(values, []) == []


def test_unknown_code_from_the_model_becomes_unclear():
    values = verify_codes({"governing_law": found("Algérie"), "place_of_performance": found("fr"),
                           "parties": found([{"name": "X", "country": "Atlantis"}])})
    assert values["governing_law"]["status"] == "unclear" and values["governing_law"]["value"] is None
    assert values["place_of_performance"]["value"] == "FR"
    assert values["parties"]["value"][0]["country"] is None


def test_user_set_values_are_never_overwritten():
    existing = {"values": {"governing_law": found("FR"), "forum": found({"type": "court"})}, "user_set": ["governing_law"]}
    merged = merge_extracted(existing, {"governing_law": found("DZ"), "forum": found({"type": "arbitration"})})
    assert merged["values"]["governing_law"]["value"] == "FR"
    assert merged["values"]["forum"]["value"] == {"type": "arbitration"}
    assert merged["user_set"] == ["governing_law"] and merged["stale"] is False

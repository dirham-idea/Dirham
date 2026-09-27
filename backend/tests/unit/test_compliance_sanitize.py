from app.services.compliance_check import _sanitize_finding_data


def test_unknown_domains_are_mapped_to_schema_values():
    out = _sanitize_finding_data({"domain": "tariff_classification"})
    assert out["domain"] == "financial"
    assert _sanitize_finding_data({"domain": "regulatory"})["domain"] == "legal"


def test_known_domain_untouched():
    assert _sanitize_finding_data({"domain": "legal"})["domain"] == "legal"


def test_clause_ids_become_strings():
    out = _sanitize_finding_data({"affected_clauses": [{"clause_id": 3}, {"clause_id": "2.1"}]})
    assert [c["clause_id"] for c in out["affected_clauses"]] == ["3", "2.1"]


def test_priorities_normalized_to_ints():
    out = _sanitize_finding_data({
        "remediation_actions": [{"priority": "High"}, {"priority": "unknown"}, {"priority": 2.5}, {"priority": 4}]
    })
    assert [a["priority"] for a in out["remediation_actions"]] == [4, 3, 3, 4]


def test_input_not_mutated_at_top_level():
    data = {"domain": "commercial"}
    _sanitize_finding_data(data)
    assert data["domain"] == "commercial"

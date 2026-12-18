"""Typed contract facts (FR-LAW-13, #4): the model reads, code verifies.
The agent is stubbed at its boundary; nothing here calls a model."""
from types import SimpleNamespace

import pytest

from app.exceptions import LLMInvalidOutput, LLMUnavailable
from app.services import fact_extractor as fx

CLAUSES = [
    {"clause_id": "3", "heading": "Période d'essai", "text": "Le salarié est soumis à une période d’essai de trois (3) mois, renouvelable une fois."},
    {"clause_id": "7", "heading": "Préavis", "text": "La résiliation est notifiée moyennant un préavis d'un mois."},
    {"clause_id": "9", "heading": None, "text": "يخضع هذا العقد للقانون الجزائري."},
]


def _fact(status, value=None, clause_id=None, quote=None):
    return {"value": value, "status": status, "clause_id": clause_id, "source_quote": quote, "note": None}


def test_schemas_follow_the_domains_of_the_contract():
    assert fx.schemas_for("Employment", ["Le salarié…"]) == ["CommonFacts", "EmploymentFacts"]
    # A commercial contract also gets the subordination indicators of the
    # cross-domain requalification rule (#52).
    assert fx.schemas_for("Commercial", ["Le Prestataire traite les données personnelles du Client."]) == [
        "CommonFacts", "CommercialFacts", "DataFacts", "SubordinationFacts"]
    assert fx.schemas_for(None, ["Le loyer est payable d'avance."]) == ["CommonFacts"]


def test_output_model_has_one_field_per_schema():
    model = fx.output_model(["CommonFacts", "EmploymentFacts"])
    assert set(model.model_fields) == {"CommonFacts", "EmploymentFacts"}


def test_a_quoted_fact_is_kept_whatever_the_apostrophes_accents_or_diacritics():
    raw = {"EmploymentFacts": {
        "probation": _fact("found", {"amount": 3, "unit": "month"}, "3", "période d'essai de trois (3) mois"),
    }, "CommonFacts": {
        "governing_law": _fact("found", "droit algérien", "9", "يَخضع هذا العقد للقانون الجزائري"),
    }}
    facts, counts = fx.verify(raw, CLAUSES)
    assert facts["EmploymentFacts"]["probation"]["status"] == "found"
    assert facts["EmploymentFacts"]["probation"]["value"] == {"amount": 3, "unit": "month"}
    assert facts["CommonFacts"]["governing_law"]["status"] == "found"
    assert counts == {"found": 2, "absent": 0, "unclear": 0, "downgraded": 0}


@pytest.mark.parametrize("fact, reason", [
    (_fact("found", {"amount": 6, "unit": "month"}, "3", "période d'essai de six (6) mois"), "quote is not in clause 3"),
    (_fact("found", {"amount": 1, "unit": "month"}, "42", "un préavis d'un mois"), "clause 42 is not in this contract"),
    (_fact("found", None, "7", "un préavis d'un mois"), "found without a value"),
    (_fact("found", {"amount": 1, "unit": "month"}, "7", ""), "quote is not in clause 7"),
])
def test_an_unverified_found_fact_becomes_unclear_and_loses_its_value(fact, reason):
    facts, counts = fx.verify({"EmploymentFacts": {"notice_period": fact}}, CLAUSES)
    out = facts["EmploymentFacts"]["notice_period"]
    assert out["status"] == "unclear" and out["value"] is None
    assert out["note"] == f"Not verified: {reason}"
    assert counts["downgraded"] == 1 and counts["unclear"] == 1 and counts["found"] == 0


def test_absent_facts_carry_nothing_and_unclear_ones_keep_only_a_verified_source():
    raw = {"EmploymentFacts": {
        "weekly_hours": _fact("absent", 40, "3", "quarante heures"),
        "trial_renewal": _fact("unclear", True, "3", "renouvelable une fois"),
        "salary": _fact("unclear", None, "7", "un salaire de 100 000 DA"),
    }}
    facts, _ = fx.verify(raw, CLAUSES)
    assert facts["EmploymentFacts"]["weekly_hours"] == _fact("absent")
    assert facts["EmploymentFacts"]["trial_renewal"]["clause_id"] == "3"
    assert facts["EmploymentFacts"]["salary"]["clause_id"] is None and facts["EmploymentFacts"]["salary"]["source_quote"] is None


class _Agent:
    output = None
    error = None

    def __init__(self, **kwargs):
        self.model = SimpleNamespace(id="stub")
        _Agent.kwargs = kwargs

    def run(self, prompt):
        _Agent.prompt = prompt
        if _Agent.error:
            raise _Agent.error
        return SimpleNamespace(content=_Agent.output, status=None)


def _absent_all(model):
    return {name: {key: _fact("absent") for key in field.annotation.model_fields}
            for name, field in model.model_fields.items()}


def test_extract_facts_verifies_the_agents_answer(monkeypatch):
    model = fx.output_model(["CommonFacts", "EmploymentFacts"])
    data = _absent_all(model)
    data["EmploymentFacts"]["probation"] = _fact("found", {"amount": 3, "unit": "month"}, "3", "période d’essai de trois (3) mois")
    data["EmploymentFacts"]["notice_period"] = _fact("found", {"amount": 2, "unit": "month"}, "7", "un préavis de deux mois")
    _Agent.output, _Agent.error = model.model_validate(data), None
    monkeypatch.setattr(fx, "Agent", _Agent)

    record = fx.extract_facts(CLAUSES, ["CommonFacts", "EmploymentFacts"])
    assert record["schemas"] == ["CommonFacts", "EmploymentFacts"] and record["version"] == fx.FACTS_VERSION
    assert record["facts"]["EmploymentFacts"]["probation"]["status"] == "found"
    assert record["facts"]["EmploymentFacts"]["notice_period"]["status"] == "unclear"
    assert record["counts"]["downgraded"] == 1
    assert "[Clause 3] Période d'essai:" in _Agent.prompt and _Agent.kwargs["output_schema"] is model
    checklist = _Agent.kwargs["instructions"][-1]
    assert "EmploymentFacts.probation" in checklist and "CommonFacts.contract_date (As written" in checklist


def test_prefixed_clause_ids_from_the_model_are_matched():
    raw = {"CommonFacts": {"governing_law": _fact("found", "droit algérien", "Clause 9", "للقانون الجزائري")},
           "EmploymentFacts": {"probation": _fact("found", {"amount": 3, "unit": "month"}, "[Clause 3]", "trois (3) mois")}}
    facts, counts = fx.verify(raw, CLAUSES)
    assert facts["CommonFacts"]["governing_law"]["clause_id"] == "9"
    assert facts["EmploymentFacts"]["probation"]["clause_id"] == "3"
    assert counts["found"] == 2


def test_an_agent_failure_raises_a_typed_error_instead_of_absent_facts(monkeypatch):
    monkeypatch.setattr(fx, "Agent", _Agent)
    _Agent.output, _Agent.error = None, ConnectionError("brev down")
    with pytest.raises(LLMUnavailable):
        fx.extract_facts(CLAUSES, ["CommonFacts"])
    _Agent.output, _Agent.error = "not json", None
    with pytest.raises(LLMInvalidOutput):
        fx.extract_facts(CLAUSES, ["CommonFacts"])


def test_a_note_written_by_the_model_is_dropped():
    fact = {**_fact("found", ["fr"], "7", "un préavis d'un mois"), "note": "Inferred from the language of the clauses"}
    facts, _ = fx.verify({"CommonFacts": {"language_versions": fact}}, CLAUSES)
    assert facts["CommonFacts"]["language_versions"]["note"] is None

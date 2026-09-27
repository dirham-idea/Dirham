"""Clause regeneration (FR-AI-07/FR-AI-08): finding filtering, and that a
broken/misbehaving agent never gets to fake a result. No real LLM here —
the agent is stubbed at its boundary (create_regeneration_agent)."""
import pytest

from app.exceptions import LLMInvalidOutput
from app.models.documentUploaded import ContractDocument
from app.services.clause_regeneration import (
    ClauseRegenerationResult,
    _clause_findings,
    regenerate_clause,
)


def _contract_with_findings() -> ContractDocument:
    return ContractDocument(
        file_name="nda.txt",
        file_id="f1",
        content="...",
        clauses=[
            {"clause_id": "1", "text": "Liability is unlimited.", "heading": "Liability", "level": 1},
            {"clause_id": "2", "text": "Either party may terminate at will.", "heading": "Termination", "level": 1},
        ],
        risks=[
            {
                "finding_id": "COMP-001",
                "affected_clauses": [{"clause_id": "1", "heading": "Liability"}],
            },
            {
                "finding_id": "COMP-002",
                "affected_clauses": [{"clause_id": "2", "heading": "Termination"}],
            },
        ],
    )


async def test_clause_findings_filters_by_affected_clause_id(db):
    contract = _contract_with_findings()
    findings = _clause_findings(contract, "1")
    assert [f["finding_id"] for f in findings] == ["COMP-001"]


async def test_clause_findings_empty_when_no_risks(db):
    contract = ContractDocument(
        file_name="nda.txt", file_id="f1", content="...",
        clauses=[{"clause_id": "1", "text": "x", "level": 1}],
    )
    assert _clause_findings(contract, "1") == []


class _FakeResponse:
    def __init__(self, content):
        self.content = content


class _FakeAgent:
    model = type("M", (), {"id": "fake-model"})()

    def __init__(self, result_or_exc):
        self._result_or_exc = result_or_exc

    def run(self, prompt):
        if isinstance(self._result_or_exc, Exception):
            raise self._result_or_exc
        return _FakeResponse(self._result_or_exc)


async def test_regenerate_clause_drops_finding_ids_the_agent_invented(db, monkeypatch):
    contract = _contract_with_findings()
    fake_result = ClauseRegenerationResult(
        text="Liability is capped at fees paid in the prior 12 months.",
        rationale="Caps liability per policy.",
        addressed_finding_ids=["COMP-001", "COMP-999-MADE-UP"],
    )
    monkeypatch.setattr(
        "app.services.clause_regeneration.create_regeneration_agent",
        lambda: _FakeAgent(fake_result),
    )

    result = regenerate_clause(contract, "1")

    assert result.addressed_finding_ids == ["COMP-001"]


async def test_regenerate_clause_missing_clause_raises_value_error(db):
    contract = _contract_with_findings()
    with pytest.raises(ValueError):
        regenerate_clause(contract, "does-not-exist")


async def test_regenerate_clause_maps_agent_failure_to_typed_error(db, monkeypatch):
    contract = _contract_with_findings()
    monkeypatch.setattr(
        "app.services.clause_regeneration.create_regeneration_agent",
        lambda: _FakeAgent(RuntimeError("model returned garbage")),
    )

    with pytest.raises(LLMInvalidOutput):
        regenerate_clause(contract, "1")

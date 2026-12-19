import json

import pytest

from app.services.compliance_check import _parse_agent_json

PAYLOAD = {"findings": [{"finding_id": "COMP-001"}], "compliance_score": 0.65}


def test_plain_json():
    assert _parse_agent_json(json.dumps(PAYLOAD)) == PAYLOAD


def test_fenced_json():
    assert _parse_agent_json(f"```json\n{json.dumps(PAYLOAD)}\n```") == PAYLOAD


def test_preamble_from_tool_call_turn_is_skipped():
    raw = "Je vérifie cette clause de litige au regard de nos politiques." + json.dumps(PAYLOAD, indent=2)
    assert _parse_agent_json(raw) == PAYLOAD


def test_trailing_text_is_ignored():
    assert _parse_agent_json(json.dumps(PAYLOAD) + "\nHope this helps.") == PAYLOAD


def test_no_json_still_raises():
    with pytest.raises(json.JSONDecodeError):
        _parse_agent_json("I could not complete the review.")

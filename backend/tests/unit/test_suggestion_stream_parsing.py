import json

from app.services.suggestions import _parse_stream_line

SUGGESTION = {
    "type": "suggestion",
    "suggestion": {
        "title": "Add a liability cap",
        "action": "add",
        "tags": [{"name": "liability"}],
        "body": "Liability is capped at the fees paid in the prior 12 months.",
        "relevance_score": 0.9,
    },
}


def test_valid_suggestion_line_parses():
    item = _parse_stream_line(json.dumps(SUGGESTION))
    assert item is not None and item.type == "suggestion"


def test_paragraph_line_parses():
    item = _parse_stream_line(json.dumps({"type": "paragraph", "text": "Overview"}))
    assert item is not None and item.type == "paragraph"


def test_non_json_line_is_dropped():
    assert _parse_stream_line("Sure! Here are some suggestions:") is None


def test_unknown_type_is_dropped():
    assert _parse_stream_line(json.dumps({"type": "other"})) is None


def test_schema_invalid_suggestion_is_dropped():
    bad = {"type": "suggestion", "suggestion": {"title": "missing fields"}}
    assert _parse_stream_line(json.dumps(bad)) is None

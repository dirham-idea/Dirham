"""NFR-01 / FR-AI-04: a failed suggestions agent must raise a typed error,
not silently return an empty suggestions list. Mocked at the agent
boundary — no Ollama call, per AGENTS.md."""

from unittest.mock import MagicMock

import pytest

from app.exceptions import HTTPBaseException
from app.services import suggestions as sugg


def test_generate_suggestions_raises_instead_of_returning_empty_list(monkeypatch):
    fake_agent = MagicMock()
    fake_agent.run.side_effect = ConnectionError("ollama unreachable")
    monkeypatch.setattr(sugg, "create_suggestions_agent", lambda: fake_agent)

    with pytest.raises(HTTPBaseException):
        sugg.generate_suggestions(content="Some contract text")


def test_generate_suggestions_still_returns_result_on_success(monkeypatch):
    expected = sugg.SuggestionsResponse(suggestions=[])
    response = MagicMock()
    response.content = expected

    fake_agent = MagicMock()
    fake_agent.run.return_value = response
    monkeypatch.setattr(sugg, "create_suggestions_agent", lambda: fake_agent)

    result = sugg.generate_suggestions(content="Some contract text")

    assert result is expected

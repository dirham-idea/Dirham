"""Pure logic for #47's per-contract versions: content hashing and the
line-level diff summary. No database, no LLM."""
from app.services.versioning import compute_content_hash, summarize_diff


def test_content_hash_is_deterministic_and_content_sensitive():
    assert compute_content_hash("hello") == compute_content_hash("hello")
    assert compute_content_hash("hello") != compute_content_hash("world")


def test_content_hash_never_fabricated_for_missing_content():
    # None must hash the same as "" rather than raising or faking a value.
    assert compute_content_hash(None) == compute_content_hash("")


def test_summarize_diff_counts_added_and_removed_lines():
    old = "line1\nline2\nline3"
    new = "line1\nline2 edited\nline3\nline4"
    result = summarize_diff(old, new)
    assert result["lines_added"] == 2  # "line2 edited" and "line4"
    assert result["lines_removed"] == 1  # original "line2"
    assert result["changed"] is True


def test_summarize_diff_unchanged_content_reports_no_change():
    result = summarize_diff("same content", "same content")
    assert result == {"lines_added": 0, "lines_removed": 0, "changed": False}


def test_summarize_diff_handles_missing_content():
    result = summarize_diff(None, "brand new content")
    assert result["lines_added"] == 1
    assert result["lines_removed"] == 0
    assert result["changed"] is True

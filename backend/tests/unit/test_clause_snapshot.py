"""FR-REV-02: a clause's text hash ignores what the citation checks ignore."""
from app.models.documentUploaded import clause
from app.services.versioning import clause_text_hash, clauses_snapshot


def test_hash_ignores_case_spacing_accents_and_arabic_diacritics():
    assert clause_text_hash("La  période d'essai") == clause_text_hash("la periode d’essai")
    assert clause_text_hash("مُدَّةُ التجربة") == clause_text_hash("مدة التجربه")


def test_hash_changes_with_the_words():
    assert clause_text_hash("one month") != clause_text_hash("two months")


def test_snapshot_reads_models_and_dicts():
    snap = clauses_snapshot([
        clause(clause_id="1", heading="Term", text="One year.", level=1),
        {"clause_id": "2", "text": "Two years.", "level": 1},
    ])
    assert [s.clause_id for s in snap] == ["1", "2"]
    assert snap[0].heading == "Term" and snap[1].heading is None
    assert snap[0].text_hash == clause_text_hash("One year.")


def test_empty_clauses_give_an_empty_snapshot():
    assert clauses_snapshot(None) == []

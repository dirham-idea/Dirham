"""#45: clause text is always a slice of the contract, never re-typed by a
model. Numbering is found by code; anchors (LLM-proposed opening words) are
placed by code; coverage is checked. No LLM: agents are stubbed."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from app.exceptions import ExtractionFailed, LLMInvalidOutput, LLMUnavailable
from app.services import segmenter
from app.services.clause_segmenter import (
    Anchor,
    clause_text,
    coverage,
    segment_by_numbering,
    spans_from_anchors,
)

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "brev_eval"


def _norm(text):
    return " ".join(text.split())


def _assert_verbatim(text, clauses_text):
    for t in clauses_text:
        assert _norm(t) in _norm(text)


def test_english_fixture_is_split_on_its_numbering():
    text = (FIXTURES / "contract_en.txt").read_text()
    spans = segment_by_numbering(text)
    ids = [s.clause_id for s in spans]
    assert ids[:5] == ["0", "1", "1.1", "1.2", "2"] and ids[-2:] == ["11", "11.1"]
    by_id = {s.clause_id: s for s in spans}
    assert by_id["1"].heading == "Definitions" and by_id["1"].level == 1 and by_id["1.1"].level == 2
    assert by_id["0"].preamble and by_id["0"].heading == "Preamble"
    # (a)/(b)/(c) stay inside their clause
    assert "(c) provide monthly service reports." in clause_text(text, by_id["3.2"])
    assert "unlimited" in clause_text(text, by_id["8.1"])
    _assert_verbatim(text, [clause_text(text, s) for s in spans])
    assert coverage(text, spans) > 0.9


def test_arabic_fixture_with_arabic_indic_digits():
    text = (FIXTURES / "contract_ar.txt").read_text()
    spans = segment_by_numbering(text)
    assert [s.clause_id for s in spans] == ["0"] + [str(i) for i in range(1, 11)]
    by_id = {s.clause_id: s for s in spans}
    assert by_id["5"].heading == "شروط الدفع"
    assert clause_text(text, by_id["5"]).startswith("٥. شروط الدفع:")
    _assert_verbatim(text, [clause_text(text, s) for s in spans])


def test_french_articles_with_premier_and_dashes():
    text = (
        "CONTRAT DE PRESTATION\n\nEntre les soussignés : A et B.\n\n"
        "Article premier - Objet\nLe présent contrat a pour objet la fourniture de services.\n\n"
        "Article 2 : Durée\nLe contrat est conclu pour 24 mois.\n24 mois après la signature, il est renouvelable.\n\n"
        "Article 3 – Prix\nLe prix est fixé à 100 000 DA.\n"
    )
    spans = segment_by_numbering(text)
    assert [(s.clause_id, s.heading) for s in spans] == [("0", "Preamble"), ("1", "Objet"), ("2", "Durée"), ("3", "Prix")]
    # "24 mois après…" starts with a number but doesn't continue the numbering
    assert "24 mois après la signature" in clause_text(text, spans[2])


def test_arabic_article_ordinals():
    text = "المادة الأولى: موضوع العقد\nيلتزم المورد بالتوريد.\nالمادة الثانية: المدة\nسنة واحدة.\nالمادة 3 : السعر\nثابت."
    assert [(s.clause_id, s.heading) for s in segment_by_numbering(text)] == [
        ("1", "موضوع العقد"), ("2", "المدة"), ("3", "السعر"),
    ]


def test_roman_sections():
    text = "I. Parties\nA and B.\nII. Object\nServices.\nIII. Price\n100."
    assert [s.clause_id for s in segment_by_numbering(text)] == ["1", "2", "3"]


def test_out_of_sequence_numbers_are_body_text():
    text = "1. Term\nThe term is 12 months.\n12 months later it ends.\n2. Price\n5 units cost 100."
    spans = segment_by_numbering(text)
    assert [s.clause_id for s in spans] == ["1", "2"]


def test_unnumbered_text_gives_no_spans():
    assert segment_by_numbering("This agreement is made between A and B.\nA shall pay B.") == []
    assert segment_by_numbering("1. Only one numbered line\nand body") == []


def test_anchors_are_placed_in_order_whatever_the_spacing_or_case():
    text = "Preamble.\n\nThe  Supplier shall deliver\nthe goods.\nTHE CUSTOMER shall pay within 30 days."
    spans = spans_from_anchors(text, [
        Anchor("1", None, 1, "The Supplier shall deliver"),
        Anchor("2", "Payment", 1, "the customer shall pay"),
    ], offset=0)
    assert clause_text(text, spans[0]) == "The  Supplier shall deliver\nthe goods."
    assert clause_text(text, spans[1]) == "THE CUSTOMER shall pay within 30 days."
    assert spans[1].heading == "Payment"


def test_an_anchor_not_in_the_text_is_an_error():
    with pytest.raises(LLMInvalidOutput):
        spans_from_anchors("A shall pay B.", [Anchor("1", None, 1, "A must pay B")])


def test_anchors_out_of_order_are_an_error():
    with pytest.raises(LLMInvalidOutput):
        spans_from_anchors("first clause. second clause.", [Anchor("1", None, 1, "second"), Anchor("2", None, 1, "first")])


def test_offset_places_window_spans_in_the_whole_document():
    spans = spans_from_anchors("B shall pay.", [Anchor("1", None, 1, "B shall")], offset=100)
    assert (spans[0].start, spans[0].end) == (100, 112)


def test_coverage_counts_every_clause_including_the_preamble():
    text = "Title here.\n1. A\nx\n2. B\ny"
    spans = segment_by_numbering(text)
    assert coverage(text, spans) == 1.0
    assert coverage(text, spans[1:]) == pytest.approx(len("1.Ax2.By") / len("Titlehere.1.Ax2.By"), abs=1e-3)


def test_numbering_that_starts_late_falls_back_to_anchors(monkeypatch):
    text = ("Unnumbered recitals that go on and on. " * 20) + "\n1. one\n2. two"
    _FakeAgent.outputs = [_anchor_result("Unnumbered recitals that go on")]
    monkeypatch.setattr(segmenter, "Agent", _FakeAgent)
    r = segmenter.extract_clauses(text)
    assert r.method == segmenter.ExtractionMethod.ANCHORS and r.coverage == 1.0


# --- extract_clauses, with the LLM stubbed -----------------------------------

def test_numbered_contract_needs_only_the_classifier(monkeypatch):
    monkeypatch.setattr(segmenter, "classify_category", lambda text: segmenter.ContractCategory.COMMERCIAL)
    monkeypatch.setattr(segmenter, "_anchor_spans", lambda text: pytest.fail("no anchors for a numbered contract"))
    text = (FIXTURES / "contract_en.txt").read_text()
    r = segmenter.extract_clauses(text)
    assert r.method == segmenter.ExtractionMethod.NUMBERING
    assert r.category == segmenter.ContractCategory.COMMERCIAL and r.total_clauses == len(r.clauses) == 31
    assert r.coverage > 0.9
    _assert_verbatim(text, [c.text for c in r.clauses])


def test_classifier_down_keeps_the_clauses_and_leaves_the_category_unset(monkeypatch):
    def down(text):
        raise LLMUnavailable("brev down")

    monkeypatch.setattr(segmenter, "classify_category", down)
    r = segmenter.extract_clauses((FIXTURES / "contract_ar.txt").read_text())
    assert r.category is None and r.total_clauses == 11


class _FakeAgent:
    outputs = []

    def __init__(self, **kwargs):
        self.model = SimpleNamespace(id="stub")

    def run(self, prompt):
        return SimpleNamespace(content=_FakeAgent.outputs.pop(0), status=None)


def _anchor_result(*anchors):
    return segmenter.AnchorResult(
        category=segmenter.ContractCategory.EMPLOYMENT,
        clauses=[segmenter.ClauseAnchor(clause_id=str(i), level=1, anchor=a) for i, a in enumerate(anchors, start=1)],
    )


def test_unnumbered_contract_uses_anchors_and_slices_the_source(monkeypatch):
    text = "The Employee shall work forty hours a week.\nThe Employer shall pay the salary monthly."
    _FakeAgent.outputs = [_anchor_result("The Employee shall work", "The Employer shall pay")]
    monkeypatch.setattr(segmenter, "Agent", _FakeAgent)
    r = segmenter.extract_clauses(text)
    assert r.method == segmenter.ExtractionMethod.ANCHORS and r.category == segmenter.ContractCategory.EMPLOYMENT
    assert [c.text for c in r.clauses] == text.split("\n")
    assert r.coverage == 1.0


def test_a_paraphrased_anchor_fails_the_extraction(monkeypatch):
    _FakeAgent.outputs = [_anchor_result("The worker must work")]
    monkeypatch.setattr(segmenter, "Agent", _FakeAgent)
    with pytest.raises(LLMInvalidOutput):
        segmenter.extract_clauses("The Employee shall work forty hours a week.")


def test_text_before_the_first_anchor_is_kept_as_a_preamble(monkeypatch):
    text = "Between A and B.\nThe Employer shall pay the salary monthly."
    _FakeAgent.outputs = [_anchor_result("The Employer shall pay")]
    monkeypatch.setattr(segmenter, "Agent", _FakeAgent)
    r = segmenter.extract_clauses(text)
    assert [(c.clause_id, c.text) for c in r.clauses] == [("0", "Between A and B."), ("1", text.split("\n")[1])]


def test_low_coverage_fails_the_extraction(monkeypatch):
    monkeypatch.setattr(segmenter, "classify_category", lambda text: None)
    monkeypatch.setattr(segmenter, "coverage", lambda text, spans: 0.5)
    with pytest.raises(ExtractionFailed, match="Only 50% of the document"):
        segmenter.extract_clauses((FIXTURES / "contract_en.txt").read_text())


def test_long_unnumbered_contract_is_sent_in_windows(monkeypatch):
    monkeypatch.setattr(segmenter.settings, "EXTRACTION_WINDOW_CHARS", 60)
    first, second = "The Employee shall work forty hours a week.", "The Employer shall pay the salary monthly."
    text = f"{first}\n\n{second}"
    # the second window's text before its anchor ("\n" only here) joins clause 1
    _FakeAgent.outputs = [_anchor_result("The Employee shall"), _anchor_result("The Employer shall")]
    monkeypatch.setattr(segmenter, "Agent", _FakeAgent)
    r = segmenter.extract_clauses(text)
    assert [c.text for c in r.clauses] == [first, second] and _FakeAgent.outputs == []


def test_windows_cut_at_blank_lines_and_cover_everything():
    text = "aaaa\n\nbbbb\n\ncccc"
    pieces = segmenter.windows(text, 8)
    assert "".join(p for _, p in pieces) == text
    assert all(text[o:o + len(p)] == p for o, p in pieces)
    assert pieces[0][1] == "aaaa\n\n"

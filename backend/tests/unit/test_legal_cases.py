"""Dirham Lawyer: highlights point at real words, documents are filled in
code with visible gaps, deadlines are computed from the case's dates."""
from datetime import date

from app.models.legal_case import Highlight, LegalCase
from app.services import legal_case_catalog as cat
from app.services import legal_cases as svc
from app.services.legal_cases import IntakeItem, IntakeReading


def _case(**kw) -> LegalCase:
    # model_construct: a Beanie document can't be built before init_beanie,
    # and these tests touch no database.
    return LegalCase.model_construct(org_id="o", created_by="u", **kw)


NOTE = "Mon client Karim Benali a été licencié le 3 mars 2026 par SARL Batimed.  Il réclame 450000 DA."


def test_locate_ignores_case_and_spacing_and_skips_taken_spans():
    assert svc.locate(NOTE, "karim   BENALI", []) == (11, 23)
    assert svc.locate("A et A", "A", [(0, 1)]) == (5, 6)
    assert svc.locate(NOTE, "Batimed SPA", []) is None
    assert svc.locate(NOTE, "  ", []) is None


def test_place_highlights_drops_quotes_not_in_the_note():
    items = [
        {"kind": "fact", "field": "client_name", "quote": "Karim Benali", "value": "Karim Benali"},
        {"kind": "amount", "field": "amount_claimed", "quote": "450000 DA", "value": "450000"},
        {"kind": "date", "field": "nope", "quote": "12 avril", "value": "2026-04-12"},
        {"kind": "weird", "field": None, "quote": "SARL Batimed", "value": None},
    ]
    highlights, dropped = svc.place_highlights(NOTE, items, {"client_name": "party", "amount_claimed": "amount"})
    assert dropped == 1
    assert [NOTE[h.start:h.end] for h in highlights] == ["Karim Benali", "SARL Batimed", "450000 DA"]
    assert highlights[1].kind == "fact" and highlights[1].value == "SARL Batimed"
    # a known field sets the kind, whatever the model said
    assert highlights[0].kind == "party" and highlights[2].kind == "amount"


def test_merge_fields_never_overwrites_the_lawyer():
    hs = [Highlight(start=0, end=1, kind="party", field="opponent_name", value="Batimed"),
          Highlight(start=2, end=3, kind="amount", field="amount_claimed", value="450000")]
    assert svc.merge_fields({"opponent_name": "SARL Batimed"}, hs) == {
        "opponent_name": "SARL Batimed", "amount_claimed": "450000"}


def test_render_marks_each_missing_fact_once():
    t = cat.TEMPLATES["mise_en_demeure"]
    out = svc.render_document(t, {"client_name": "Karim", "opponent_name": "Batimed"}, {"client_request": "Demande du client"})
    text = "\n".join(s["text"] for s in out["sections"])
    assert "Karim" in text and "{{" not in text
    assert "[à compléter : Demande du client]" in text
    assert out["missing"].count("client_request") == 1


def test_every_template_placeholder_is_a_known_field():
    known = {f.key for c in [None, *cat.CASE_TYPES.values()] for f in cat.fields_for(c)} | set(cat.SYSTEM_FIELDS)
    for t in cat.TEMPLATES.values():
        for s in t.sections:
            assert set(svc._PLACEHOLDER.findall(s.text)) <= known, t.template_id
    for c in cat.CASE_TYPES.values():
        assert all(d in cat.TEMPLATES for d in cat.documents_for(c))
        assert all(d.from_field in {f.key for f in cat.fields_for(c)} for d in c.deadlines)


def test_deadlines_add_calendar_months():
    labor = cat.get_case_type("labor")
    [d] = svc.compute_deadlines(labor, {"pv_non_conciliation_date": "31/08/2026"}, date(2026, 9, 1))
    assert d["due_date"] == "2027-02-28" and d["days_left"] == 180 and d["verified"]
    [d] = svc.compute_deadlines(labor, {}, date(2026, 9, 1))
    assert d["due_date"] is None


def test_missing_required_needs_a_type_then_its_facts():
    case = _case(client_name="Karim")
    assert svc.missing_required(case)[0] == "case_type"
    case.case_type = "civil"
    case.fields = {"opponent_name": "B", "facts_summary": "x", "client_request": "y"}
    assert svc.missing_required(case) == []


def test_apply_reading_keeps_a_chosen_type_and_ignores_an_unknown_one():
    case = _case(client_name="Karim", intake_text=NOTE, case_type="civil")
    svc.apply_reading(case, IntakeReading(case_type="labor", items=[
        IntakeItem(kind="party", field="opponent_name", quote="SARL Batimed", value="SARL Batimed")]))
    assert case.case_type == "civil" and case.analysis.suggested_case_type == "labor"
    assert case.fields["opponent_name"] == "SARL Batimed"

    other = _case(client_name="Karim", intake_text=NOTE)
    svc.apply_reading(other, IntakeReading(case_type="maritime"))
    assert other.case_type is None and other.analysis.suggested_case_type is None

"""The live interview reader's output is applied by code: these pin what code
decides (lawyer edits win, quotes must be in the transcript, at most two open
AI questions), with the agent stubbed out."""
from app.models.legal_case import IntakeAnalysis, LegalCase, LiveQuestion, TranscriptLine
from app.services.live_interview import LiveFill, LiveQuestionOut, LiveReading, apply_live


def _case(**kw) -> LegalCase:
    lines = [TranscriptLine(speaker="client", text="أنا كريم بلعيد، كنت نخدم chef de chantier عند Batimed")]
    base = dict(
        org_id="o", created_by="u", client_name="Nouveau client", case_type="labor", intake_text="",
        highlights=[], fields={}, recordings=[], transcript=lines, field_sources={}, field_quotes={},
        live_questions=[], asked_fields=[], alerts=[], live_read_count=0, analysis=IntakeAnalysis(),
    )
    return LegalCase.model_construct(**{**base, **kw})


def test_fills_with_a_quote_heard_and_names_the_client():
    c = apply_live(_case(), LiveReading(fills=[
        LiveFill(field="client_name", value="Karim Belaïd", quote="كريم بلعيد"),
        LiveFill(field="job_title", value="Chef de chantier", quote="chef de chantier"),
    ]))
    assert c.fields == {"client_name": "Karim Belaïd", "job_title": "Chef de chantier"}
    assert c.field_sources["job_title"] == "ai"
    assert c.client_name == "Karim Belaïd"


def test_drops_a_fill_whose_quote_was_never_said():
    c = apply_live(_case(), LiveReading(fills=[LiveFill(field="monthly_salary", value="90000", quote="تسعين ألف")]))
    assert "monthly_salary" not in c.fields


def test_never_overwrites_what_the_lawyer_typed():
    c = _case(fields={"opponent_name": "SARL Batimed Est"}, field_sources={"opponent_name": "lawyer"})
    c = apply_live(c, LiveReading(fills=[LiveFill(field="opponent_name", value="Batimed", quote="Batimed")]))
    assert c.fields["opponent_name"] == "SARL Batimed Est"


def test_ignores_unknown_fields():
    c = apply_live(_case(), LiveReading(fills=[LiveFill(field="nope", value="x", quote="Batimed")]))
    assert c.fields == {}


def test_keeps_at_most_two_open_ai_questions_and_updates_known_ones():
    c = _case(live_questions=[LiveQuestion(id="a1", question="Contrat écrit ?")])
    c = apply_live(c, LiveReading(questions=[
        LiveQuestionOut(id="a1", question="Contrat écrit ?", status="answered"),
        LiveQuestionOut(question="Inspection du travail ?", status="open"),
        LiveQuestionOut(question="Témoins ?", status="open"),
        LiveQuestionOut(question="Certificat de travail ?", status="open"),
    ]))
    assert [q.status for q in c.live_questions] == ["answered", "open", "open"]


def test_proposes_a_type_without_choosing_it():
    c = _case(case_type=None)
    c = apply_live(c, LiveReading(case_type="labor"))
    assert c.case_type is None and c.analysis.suggested_case_type == "labor"

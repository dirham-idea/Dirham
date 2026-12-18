"""Legal reasoning and the mandatory-elements checklist (FR-LAW-14/15, #10):
code decides what the agents' answers are worth. Agents are stubbed at
their boundary (_reason_batch, _check_window); nothing calls a model."""
import pytest

from app.config import settings
from app.exceptions import LLMTimeout, LLMUnavailable
from app.services import compliance_check as cc
from app.services import legal_reasoning as lr
from app.services.law_retrieval import ChecklistElement, LawArticleContext, LawContext

IMPERATIVE = "Est nulle toute clause par laquelle le sous-traitant traite les données sans instruction du responsable."
SUPPLETIVE = "Sauf convention contraire, le prix est payable au lieu de la livraison."


def _article(aid, text, clause_ids, nature="imperative", role="retrieved"):
    return LawArticleContext(article_id=aid, law_id="DZ-X", number=int(aid.rsplit("-", 1)[1]), text_fr=text, text_ar=None,
                             law_title="Loi X", jo_ref=None, source_url=None, review_status="draft", score=0.9,
                             role=role, clause_ids=clause_ids, nature=nature)


def _clause(cid, text, heading=None):
    return cc.ClauseWithCompliance(clause_id=cid, text=text, heading=heading, level=1)


CLAUSES = [
    _clause("1", "Le Prestataire traite les données du Client comme il l'entend.", "Données"),
    _clause("2", "Le prix est payable au siège du Prestataire.", "Prix"),
    _clause("3", "Le présent contrat entre en vigueur à sa signature."),  # no article retrieved for it
]
LAW = LawContext(jurisdiction="DZ", articles=[
    _article("DZ-X-art-1", IMPERATIVE, ["1"]),
    _article("DZ-X-art-2", SUPPLETIVE, ["2"], nature="suppletive"),
    _article("DZ-X-art-9", "Le contrat de sous-traitance est établi par écrit.", [], role="checklist"),
])


def _v(cid, verdict, aid=None, quote=None, **kw):
    return {"clause_id": cid, "verdict": verdict, "article_id": aid, "quote": quote, "explanation": "parce que", **kw}


# ---- batches --------------------------------------------------------------------

def test_only_clauses_with_retrieved_articles_are_sent_each_with_its_own_articles():
    (batch,) = lr.plan_batches(CLAUSES, LAW, max_chars=10_000)
    assert [c.clause_id for c in batch.clauses] == ["1", "2"]
    assert [a.article_id for a in batch.articles] == ["DZ-X-art-1", "DZ-X-art-2"]  # never the checklist-only one
    assert batch.allowed == {"1": ["DZ-X-art-1"], "2": ["DZ-X-art-2"]}
    prompt = lr.reasoning_prompt(batch)
    assert "[DZ-X-art-2 | nature suppletive | Loi X, article 2]" in prompt
    assert "[Clause 1] Données (articles: DZ-X-art-1)" in prompt


def test_batches_split_on_size_but_a_clause_always_fits_alone():
    batches = lr.plan_batches(CLAUSES, LAW, max_chars=50)
    assert [[c.clause_id for c in b.clauses] for b in batches] == [["1"], ["2"]]
    assert lr.plan_batches(CLAUSES, LawContext(jurisdiction="DZ"), 10_000) == []


# ---- verification ---------------------------------------------------------------

def _verify(verdicts):
    (batch,) = lr.plan_batches(CLAUSES, LAW, 10_000)
    report = lr.ReasoningReport()
    return lr.verify_verdicts(verdicts, batch, report), report


def test_a_violation_of_a_suppletive_article_is_never_a_violation():
    kept, report = _verify([_v("1", "ok"), _v("2", "void", "DZ-X-art-2", "le prix est payable au lieu de la livraison")])
    assert kept == []
    assert report.verdicts["deviation_allowed"] == 1 and report.verdicts["void"] == 0
    assert report.suppletive_downgraded == 1 and report.unanswered == []


@pytest.mark.parametrize("verdict, reason", [
    (_v("1", "void", "DZ-X-art-7", "toute clause par laquelle le sous-traitant"), "article was not given for this clause"),
    (_v("1", "void", "DZ-X-art-2", "le prix est payable au lieu de la livraison"), "article was not given for this clause"),
    (_v("1", "void", "DZ-X-art-9", "établi par écrit le contrat"), "article was not given for this clause"),
    (_v("1", "void", "DZ-X-art-1", "toute clause est nulle de plein droit"), "quote is not in the article text"),
    (_v("1", "reducible_by_judge", "DZ-X-art-1", None), "quote is not in the article text"),
    (_v("8", "void", "DZ-X-art-1", "toute clause par laquelle le sous-traitant"), "clause was not given to the agent"),
])
def test_a_verdict_citing_what_the_agent_was_not_given_is_dropped(verdict, reason):
    kept, report = _verify([verdict, _v("2", "ok")])
    assert kept == []
    assert report.dropped[0]["reason"] == reason
    if verdict["clause_id"] == "1":
        assert report.unanswered == ["1"]  # a dropped verdict is not an answer


def test_a_verified_violation_is_kept_and_becomes_a_cited_finding():
    kept, report = _verify([
        _v("Clause 1", "void", "DZ-X-art-1", "Est nulle toute clause par laquelle le sous-traitant traite les données",
           fix="Le Prestataire ne traite les données que sur instruction écrite du Client.", confidence=0.8),
        _v("2", "ok"),
    ])
    assert [v["clause_id"] for v in kept] == ["1"] and report.verdicts["void"] == 1 and report.verdicts["ok"] == 1
    f = cc.ComplianceFinding(**lr._finding(kept[0], 1))
    assert (f.legal_verdict, f.severity, f.source) == ("void", "high", cc.AnalysisSource.LEGAL_REASONING_AGENT)
    assert f.title == "Void under the law: Données"
    assert f.law_references[0].article_id == "DZ-X-art-1" and f.affected_clauses[0].clause_id == "1"
    assert f.proposed_text.startswith("Le Prestataire ne traite") and f.remediation_actions == []
    without_fix = cc.ComplianceFinding(**lr._finding({**kept[0], "fix": None}, 2))
    assert without_fix.remediation_actions[0].description == "Rewrite the clause to comply with article 1 of Loi X"


# ---- running --------------------------------------------------------------------

def test_findings_and_counts_from_a_run(monkeypatch):
    monkeypatch.setattr(lr, "_reason_batch", lambda batch: [
        _v("1", "reducible_by_judge", "DZ-X-art-1", "toute clause par laquelle le sous-traitant traite"),
        _v("2", "deviation_allowed", "DZ-X-art-2", "le prix est payable au lieu de la livraison"),
    ])
    findings, report, failed = lr.run_legal_reasoning(CLAUSES, LAW)
    assert [f["legal_verdict"] for f in findings] == ["reducible_by_judge"] and failed == []
    assert report["status"] == "done" and report["clauses"] == 2
    assert report["verdicts"]["deviation_allowed"] == 1


@pytest.mark.parametrize("error", [LLMTimeout("the model timed out"), LLMUnavailable("brev down")])
def test_an_agent_failure_is_a_failed_check_never_ok_for_its_clauses(monkeypatch, error):
    def _boom(batch):
        raise error
    monkeypatch.setattr(lr, "_reason_batch", _boom)
    findings, report, failed = lr.run_legal_reasoning(CLAUSES, LAW)
    assert findings == [] and report["status"] == "failed"
    assert report["verdicts"]["ok"] == 0 and report["not_checked"] == ["1", "2"]
    assert failed == [f"Legal reasoning: 2 of 2 clause(s) not checked ({error.message})"]


def test_one_failed_batch_of_two_is_partial(monkeypatch):
    def _half(batch):
        if batch.clauses[0].clause_id == "2":
            raise LLMUnavailable("brev down")
        return [_v("1", "ok")]
    monkeypatch.setattr(lr, "_reason_batch", _half)
    monkeypatch.setattr(settings, "LEGAL_REASONING_BATCH_CHARS", 50)
    _, report, failed = lr.run_legal_reasoning(CLAUSES, LAW)
    assert report["status"] == "partial" and report["not_checked"] == ["2"] and len(failed) == 1


def test_clauses_the_agent_skipped_are_reported_as_a_failed_check(monkeypatch):
    monkeypatch.setattr(lr, "_reason_batch", lambda batch: [_v("1", "ok")])
    _, report, failed = lr.run_legal_reasoning(CLAUSES, LAW)
    assert report["unanswered"] == ["2"] and failed == ["Legal reasoning: no answer for 1 clause(s)"]


# ---- checklist ------------------------------------------------------------------

ELEMENTS = [
    ChecklistElement(key="written", element="The contract is in writing", applies_when="sub-processing",
                     quote="Le contrat de sous-traitance est établi par écrit", article_id="DZ-X-art-9"),
    ChecklistElement(key="instructions", element="Acts on instructions only", applies_when="sub-processing",
                     quote="sans instruction du responsable", article_id="DZ-X-art-1"),
]
CHECK_LAW = LawContext(jurisdiction="DZ", articles=LAW.articles, checklist=ELEMENTS)


def test_an_answer_naming_a_clause_that_does_not_exist_is_dropped(monkeypatch):
    monkeypatch.setattr(lr, "_check_window", lambda elements, clauses: [
        {"key": "written", "status": "present", "clause_id": "42", "explanation": ""},
        {"key": "instructions", "status": "present", "clause_id": "Clause 1", "explanation": ""},
        {"key": "invented", "status": "absent", "clause_id": None, "explanation": ""},
    ])
    findings, report, failed = lr.run_checklist(CLAUSES, CHECK_LAW)
    assert findings == []
    assert [(r["key"], r["status"], r["clause_id"]) for r in report["elements"]] == [
        ("written", "unanswered", None), ("instructions", "present", "1")]
    assert [d["reason"] for d in report["dropped"]] == ["clause 42 is not in this contract", "not an element of the checklist"]
    assert failed == ["Law checklist: no answer for 1 element(s)"]  # never assumed present


def test_an_absent_element_is_a_missing_mandatory_finding_citing_its_article(monkeypatch):
    monkeypatch.setattr(lr, "_check_window", lambda elements, clauses: [
        {"key": "written", "status": "absent", "clause_id": "2", "explanation": "Aucune clause ne l'exige."},
        {"key": "instructions", "status": "not_applicable", "clause_id": None, "explanation": ""},
    ])
    (data,), report, failed = lr.run_checklist(CLAUSES, CHECK_LAW)
    f = cc.ComplianceFinding(**data)
    assert (f.legal_verdict, f.finding_type, f.source) == ("missing_mandatory", cc.FindingType.MISSING_CLAUSE, cc.AnalysisSource.LAW_CHECKLIST)
    assert f.law_references[0].article_id == "DZ-X-art-9" and f.affected_clauses == []
    assert report["status"] == "done" and failed == []


def test_windows_merge_present_over_absent_over_not_applicable():
    answers = [
        [{"key": "written", "status": "not_applicable", "clause_id": None}, {"key": "instructions", "status": "absent", "clause_id": None}],
        [{"key": "written", "status": "absent", "clause_id": None}, {"key": "instructions", "status": "present", "clause_id": "2"}],
    ]
    merged, dropped = lr.merge_answers(answers, ELEMENTS, {"1", "2"})
    assert (merged["written"]["status"], merged["instructions"]["status"], merged["instructions"]["clause_id"]) == ("absent", "present", "2")
    assert dropped == []
    assert [[c.clause_id for c in w] for w in lr.checklist_windows(CLAUSES, 100)] == [["1"], ["2", "3"]]


def test_a_failed_checklist_window_trusts_no_answer(monkeypatch):
    monkeypatch.setattr(settings, "LEGAL_CHECKLIST_WINDOW_CHARS", 60)
    calls = []

    def _window(elements, clauses):
        calls.append(clauses)
        if len(calls) == 2:
            raise LLMUnavailable("brev down")
        return [{"key": "written", "status": "present", "clause_id": "1"}]

    monkeypatch.setattr(lr, "_check_window", _window)
    findings, report, failed = lr.run_checklist(CLAUSES, CHECK_LAW)
    assert findings == [] and report["status"] == "failed"
    assert {r["status"] for r in report["elements"]} == {"not_checked"} and failed == ["Law checklist: brev down"]


def test_no_element_means_no_checklist_call(monkeypatch):
    monkeypatch.setattr(lr, "_check_window", lambda *a: pytest.fail("called"))
    assert lr.run_checklist(CLAUSES, LAW)[1]["status"] == "skipped"


# ---- in check_compliance ----------------------------------------------------------

def _clean_agents(monkeypatch):
    for name in ("check_compliance_risks", "check_tariff_risks"):
        monkeypatch.setattr(cc, name, lambda *a, **k: {"findings": []})


def test_a_legal_finding_is_stored_with_the_check_and_blocks_approve(monkeypatch):
    _clean_agents(monkeypatch)
    monkeypatch.setattr(lr, "_reason_batch", lambda batch: [
        _v("1", "void", "DZ-X-art-1", "Est nulle toute clause par laquelle le sous-traitant"), _v("2", "ok")])
    r = cc.check_compliance(clauses=CLAUSES, contract_id="c1", law_context="block", law=LAW)
    (f,) = r.findings
    assert f.legal_verdict == "void" and not f.uncited
    assert r.recommendation == "REVIEW_REQUIRED" and r.failed_checks == []
    assert cc.AnalysisSource.LEGAL_REASONING_AGENT in r.agents_used
    assert r.law_check["reasoning"]["verdicts"]["void"] == 1 and r.law_check["checklist"]["status"] == "skipped"
    assert "The legal review found 1 problem(s) under the law." in r.executive_summary


def test_failed_legal_agents_are_failed_checks_in_the_result(monkeypatch):
    _clean_agents(monkeypatch)  # the conftest stubs make both legal agents fail
    r = cc.check_compliance(clauses=CLAUSES, contract_id="c1", law_context="block", law=CHECK_LAW)
    assert r.findings == [] and r.recommendation == "REVIEW_REQUIRED"
    assert r.failed_checks == ["Legal reasoning: 2 of 2 clause(s) not checked (no LLM in tests)",
                               "Law checklist: no LLM in tests"]
    assert r.law_check["reasoning"]["status"] == "failed" and r.law_check["checklist"]["status"] == "failed"
    assert cc.AnalysisSource.LEGAL_REASONING_AGENT not in r.agents_used


def test_no_legal_agent_runs_when_law_was_skipped(monkeypatch):
    _clean_agents(monkeypatch)
    monkeypatch.setattr(lr, "_reason_batch", lambda *a: pytest.fail("called"))
    r = cc.check_compliance(clauses=CLAUSES, contract_id="c1", law=LAW, law_skipped="no DZ law is imported yet")
    assert r.law_check["reasoning"] == {"status": "skipped", "reason": "no DZ law is imported yet"}


def test_the_rewrite_prompt_carries_the_article_and_the_proposed_wording():
    from app.services.clause_regeneration import _build_prompt

    finding = {"finding_id": "LAW-1-1", "severity": "high", "title": "Void under the law: Données", "description": "d",
               "law_references": [{"article_id": "DZ-X-art-1", "quote": "Est nulle toute clause"}],
               "proposed_text": "Le Prestataire ne traite les données que sur instruction écrite."}
    prompt = _build_prompt("texte", "Données", [finding], None)
    assert "Law DZ-X-art-1: « Est nulle toute clause »" in prompt
    assert "Proposed compliant wording: Le Prestataire ne traite les données que sur instruction écrite." in prompt


# ---- Arabic (FR-LAW-14) -----------------------------------------------------------

AR_LAW = LawContext(jurisdiction="DZ", articles=[
    LawArticleContext(article_id="DZ-X-art-1", law_id="DZ-X", number=1, text_fr=IMPERATIVE,
                      text_ar="يعد باطلا كل بند يعالج بموجبه المعالج من الباطن المعطيات دون تعليمات من المسؤول.",
                      law_title="Loi X", jo_ref=None, source_url=None, review_status="draft", score=0.9, role="retrieved",
                      clause_ids=["1"], nature="imperative"),
])


@pytest.mark.parametrize("quote_ar, kept", [
    ("كل بند يعالج بموجبه المعالج من الباطن المعطيات", "كل بند يعالج بموجبه المعالج من الباطن المعطيات"),
    ("يُعَدّ باطلا كل بند يعالج", "يُعَدّ باطلا كل بند يعالج"),  # diacritics normalized
    ("كل شرط مخالف للنظام العام باطل", None),  # not in the Arabic text: a translation, never shown as the law
])
def test_every_law_finding_carries_arabic_and_its_arabic_quote_is_the_official_text(monkeypatch, quote_ar, kept):
    monkeypatch.setattr(lr, "_reason_batch", lambda batch: [
        _v("1", "void", "DZ-X-art-1", "Est nulle toute clause par laquelle le sous-traitant", quote_ar=quote_ar,
           explanation_ar="يسمح البند بمعالجة المعطيات دون تعليمات.", fix="Le Prestataire agit sur instruction.",
           fix_ar="لا يتصرف مقدم الخدمة إلا بناء على التعليمات."),
    ])
    (data,), _, _ = lr.run_legal_reasoning(CLAUSES[:1], AR_LAW)
    f = cc.ComplianceFinding(**data)
    assert f.title_ar == "باطل بموجب القانون: Données"
    assert f.description_ar == "يسمح البند بمعالجة المعطيات دون تعليمات."
    assert f.proposed_text_ar == "لا يتصرف مقدم الخدمة إلا بناء على التعليمات."
    assert f.law_references[0].quote_ar == kept and f.law_references[0].quote  # the finding stands on its French quote


def test_no_arabic_wording_without_a_proposed_wording(monkeypatch):
    monkeypatch.setattr(lr, "_reason_batch", lambda batch: [
        _v("1", "void", "DZ-X-art-1", "Est nulle toute clause par laquelle le sous-traitant", fix_ar="نص")])
    (data,), _, _ = lr.run_legal_reasoning(CLAUSES[:1], AR_LAW)
    assert data["proposed_text_ar"] is None and data["description_ar"] is None


def test_a_checklist_finding_is_titled_and_quoted_in_arabic(monkeypatch):
    el = ChecklistElement(key="security", element="Bound by art. 38", element_ar="ملزم بالمادة 38", applies_when="w",
                          quote="sans instruction du responsable", quote_ar="دون تعليمات من المسؤول", article_id="DZ-X-art-1")
    monkeypatch.setattr(lr, "_check_window", lambda elements, clauses: [
        {"key": "security", "status": "absent", "clause_id": None, "explanation": "e", "explanation_ar": "لا يوجد بند"}])
    (data,), report, _ = lr.run_checklist(CLAUSES, LawContext(jurisdiction="DZ", articles=AR_LAW.articles, checklist=[el]))
    f = cc.ComplianceFinding(**data)
    assert (f.title_ar, f.description_ar, f.law_references[0].quote_ar) == (
        "عنصر إلزامي ناقص: ملزم بالمادة 38", "لا يوجد بند", "دون تعليمات من المسؤول")
    assert report["elements"][0]["element_ar"] == "ملزم بالمادة 38"
    # and the citation check keeps it, since it is the Arabic text of the article
    from app.services.law_citations import validate_citations
    validate_citations([f], LawContext(jurisdiction="DZ", articles=AR_LAW.articles))
    assert f.law_references[0].quote_ar == "دون تعليمات من المسؤول" and not f.uncited


def test_the_citation_check_drops_only_an_unverified_arabic_quote():
    from app.services.law_citations import validate_citations

    f = cc.ComplianceFinding(
        finding_id="F1", finding_type="legal_risk", domain="legal", severity="high", impact="significant",
        confidence_score=0.8, title="t", description="d", affected_clauses=[{"clause_id": "1"}], source="compliance_agent",
        law_references=[{"article_id": "DZ-X-art-1", "quote": "Est nulle toute clause par laquelle", "quote_ar": "ترجمة غير موجودة في النص"}])
    validate_citations([f], AR_LAW)
    assert f.law_references[0].quote == "Est nulle toute clause par laquelle" and f.law_references[0].quote_ar is None

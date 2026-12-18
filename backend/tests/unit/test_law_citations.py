"""services/law_citations.py (#26, FR-LAW-06): a law citation survives only
when the article was given for the finding's clause and the quote is in its
text, in French or Arabic."""
from app.services import law_citations as lc
from app.services.compliance_check import AffectedClause, ComplianceFinding, LawReference
from app.services.law_retrieval import LawArticleContext, LawContext

# Loi 18-07, art. 44 and 35, as stored (JO text)
FR_44 = ("Le responsable d’un traitement ne peut transférer, les données à caractère personnel vers un Etat "
         "étranger, que sur autorisation de l’autorité nationale, conformément aux dispositions de la présente loi")
AR_44 = "لا يمكن المسؤول عن المعالجة نقل معطيات ذات طابع شخصي نحو دولة أجنبية إلا بترخيص من السلطة الوطنية"
FR_35 = "Le responsable du traitement est tenu de procéder aux rectifications nécessaires sans frais pour le demandeur"


def _article(n, fr=None, ar=None, clauses=("c1",)):
    return LawArticleContext(article_id=f"DZ-LOI-18-07-art-{n}", law_id="DZ-LOI-18-07", number=n, text_fr=fr,
                             text_ar=ar, law_title="Loi 18-07", jo_ref=None, source_url=None, review_status="draft",
                             score=0.9, role="retrieved", clause_ids=list(clauses))


LAW = LawContext(jurisdiction="DZ", articles=[_article(44, FR_44, AR_44), _article(35, FR_35, clauses=("c9",))])


def _finding(*refs, clauses=("c1",), fid="COMP-001"):
    return ComplianceFinding(
        finding_id=fid, finding_type="legal_risk", domain="data_privacy", severity="high", impact="significant",
        confidence_score=0.8, title="t", description="d", source="compliance_agent",
        affected_clauses=[AffectedClause(clause_id=c) for c in clauses],
        law_references=[LawReference(article_id=a, quote=q) for a, q in refs],
    )


def test_french_quote_matches_despite_case_accents_and_apostrophes():
    assert lc.quote_matches("ne peut transferer, les donnees a caractere personnel vers un ETAT etranger", FR_44)
    assert lc.quote_matches("que sur autorisation de l'autorite nationale", FR_44)  # ’ vs '


def test_arabic_quote_matches_with_or_without_diacritics():
    assert lc.quote_matches("نقل معطيات ذات طابع شخصي نحو دولة أجنبية", None, AR_44)
    assert lc.quote_matches("نَقْلُ مُعْطَيَاتٍ ذاتِ طابعٍ شخصيٍّ نحو دولةٍ أجنبيّة", None, AR_44)  # harakat + shadda
    assert lc.quote_matches("نقل معطيات ذات طابع شخصي نحو دوله اجنبيه", None, AR_44)  # ة/ه and أ/ا variants


def test_elided_quote_matches_in_order_only():
    assert lc.quote_matches("Le responsable d’un traitement … que sur autorisation de l’autorité nationale", FR_44)
    assert not lc.quote_matches("que sur autorisation de l’autorité nationale … Le responsable d’un traitement", FR_44)


def test_invented_paraphrased_or_trivial_quotes_fail():
    assert not lc.quote_matches("Le transfert de données à l'étranger est strictement interdit", FR_44)
    assert not lc.quote_matches("la loi", FR_44)
    assert not lc.quote_matches(None, FR_44)


def test_valid_citations_are_kept():
    f = _finding(("DZ-LOI-18-07-art-44", "vers un Etat étranger, que sur autorisation"))
    report = lc.validate_citations([f], LAW)
    assert (report.checked, report.kept, report.dropped, report.uncited) == (1, 1, [], [])
    assert f.law_references[0].article_id == "DZ-LOI-18-07-art-44" and not f.uncited


def test_failing_citations_are_dropped_counted_and_the_finding_marked_uncited():
    f = _finding(
        ("DZ-LOI-99-99-art-1", "une loi qui n'existe pas du tout"),  # not provided
        ("DZ-LOI-18-07-art-35", "procéder aux rectifications nécessaires"),  # retrieved for c9, not c1
        ("DZ-LOI-18-07-art-44", "le transfert est interdit sans exception"),  # quote not in the text
    )
    report = lc.validate_citations([f], LAW)
    assert report.checked == 3 and report.kept == 0
    assert [d["reason"] for d in report.dropped] == [
        "article was not provided to the agents",
        "article was not retrieved for the affected clauses",
        "quote is not in the article text",
    ]
    assert f.law_references == [] and f.uncited and report.uncited == ["COMP-001"]
    assert report.as_dict()["dropped"] == 3


def test_partially_valid_finding_keeps_its_good_citation_and_is_not_uncited():
    f = _finding(("DZ-LOI-18-07-art-44", "نحو دولة أجنبية إلا بترخيص"), ("DZ-LOI-18-07-art-44", "invented words here"))
    report = lc.validate_citations([f], LAW)
    assert len(f.law_references) == 1 and not f.uncited and len(report.dropped) == 1


def test_a_finding_without_affected_clauses_may_cite_any_provided_article():
    f = _finding(("DZ-LOI-18-07-art-35", "rectifications nécessaires sans frais"), clauses=())
    assert lc.validate_citations([f], LAW).kept == 1


def test_findings_without_law_references_are_untouched_and_no_law_drops_everything():
    plain = _finding()
    cited = _finding(("DZ-LOI-18-07-art-44", "vers un Etat étranger, que sur autorisation"), fid="COMP-002")
    report = lc.validate_citations([plain, cited], None)
    assert not plain.uncited and cited.uncited and report.uncited == ["COMP-002"]

"""Contract templates and the mandatory-elements checklist (#10, #30)."""
from dataclasses import dataclass
from pathlib import Path

import pytest

from app.services import contract_templates as ct
from app.services.law_library import load_law_file
from app.services.rule_engine import normalize

LAWS = {law.law_id: law for law in (load_law_file(p) for p in (Path(ct.TEMPLATES_DIR).parent / "dz").glob("*.yaml"))}


@dataclass
class C:
    clause_id: str
    heading: str
    text: str


def _refs(t: ct.ContractTemplate):
    for el in t.elements:
        yield el.article
        if el.consequence:
            yield el.consequence
    for f in t.fields:
        if f.limit:
            yield f.limit
    for c in t.clauses:
        yield from c.articles


@pytest.mark.parametrize("template_id", sorted(ct.contract_templates()))
def test_every_cited_article_exists_and_every_quote_is_verbatim(template_id):
    t = ct.get_template(template_id)
    for ref in _refs(t):
        law = LAWS.get(ref.law_id)
        assert law, f"{ref.law_id} is not in the law library"
        article = next((a for a in law.articles if a.number == ref.number), None)
        assert article, f"{ref.article_id} is not in the law library"
        if ref.quote:
            assert any(normalize(ref.quote) in normalize(x or "") for x in (article.text_fr, article.text_ar)), ref.article_id


def test_both_demo_templates_ship():
    assert {"cdd-chantier", "sous-traitance-btp"} <= set(ct.load_templates())


def _values(t, **extra):
    """The template's compliant example, over its defaults."""
    vals = {f.key: f.default for f in t.fields}
    vals.update(t.examples["conforme"].values)
    vals.update(extra)
    return vals


@pytest.mark.parametrize("template_id", sorted(ct.contract_templates()))
def test_a_drafted_contract_passes_its_own_checklist(template_id):
    t = ct.get_template(template_id)
    vals = _values(t)
    assert ct.validate_values(t, vals) == []
    clauses = [C(c["clause_id"], c["heading"], c["text"]) for c in ct.render(t, vals)]
    assert all("[" not in c.text for c in clauses), "a placeholder was left unfilled"
    checklist, findings = ct.check_contract(clauses, t.category)
    assert checklist["template_id"] == template_id
    assert checklist["present"] == checklist["total"]
    assert findings == []
    assert ct.assess(t, vals)["findings"] == []


def test_render_tags_each_clause_with_the_articles_it_rests_on():
    t = ct.get_template("cdd-chantier")
    motif = next(c for c in ct.render(t, _values(t)) if "motif" in c["elements"])
    assert "DZ-LOI-90-11-art-12" in [a["article_id"] for a in motif["articles"]]


def test_a_value_beyond_a_legal_limit_does_not_block_but_becomes_a_finding():
    t = ct.get_template("cdd-chantier")
    vals = _values(t, essai_mois=12)
    assert ct.validate_values(t, vals) == []
    [f] = ct.assess(t, vals)["findings"]
    assert f["finding_id"] == "LIM-cdd-chantier-essai_mois" and f["severity"] == "high"
    assert f["law_references"][0]["article_id"] == "DZ-LOI-90-11-art-18"
    assert "12 mois" in f["title"]
    assert f["affected_clauses"][0]["heading"].endswith("Période d'essai")


@pytest.mark.parametrize("months,flagged", [(6, False), (7, True), (10, True)])
def test_the_trial_limit_is_the_arabic_texts_six_months(months, flagged):
    t = ct.get_template("cdd-chantier")
    found = ct.assess(t, _values(t, essai_mois=months))["findings"]
    assert [f["finding_id"] for f in found] == (["LIM-cdd-chantier-essai_mois"] if flagged else [])


def test_the_article_card_shows_the_quoted_version_and_how_to_read_it():
    card = ct.article_texts(ct.get_template("cdd-chantier"))["DZ-LOI-90-11-art-18"]
    assert "ستة (06) اشهر" in card["text"] and "six (6) mois" in card["note"]


def test_missing_required_field_and_reversed_dates_are_refused():
    t = ct.get_template("cdd-chantier")
    errors = ct.validate_values(t, _values(t, salarie="", date_fin="2026-01-01"))
    assert {e.key for e in errors} == {"salarie", "date_fin"}


def test_an_empty_optional_passage_is_dropped_and_its_mention_reported():
    t = ct.get_template("cdd-chantier")
    a = ct.assess(t, _values(t, date_fin=""))
    duree = next(c for c in a["clauses"] if "duree" in c["elements"])
    assert duree["text"] == "Le contrat prend effet le 04/01/2027."
    assert {i["element_id"]: i["status"] for i in a["checklist"]["items"]}["duree"] == "missing"
    assert [w["key"] for w in a["warnings"]] == ["date_fin"]


def test_a_clause_made_only_of_an_empty_passage_disappears_and_the_rest_renumber():
    t = ct.get_template("sous-traitance-btp")
    vals = _values(t, penalite_taux="", penalite_plafond="")
    kept = ct.render(t, vals)
    assert not any("Pénalités" in c["heading"] for c in kept)
    assert [c["clause_id"] for c in kept] == [str(i) for i in range(1, len(kept) + 1)]
    assert kept[3]["heading"].startswith("Article 4 — Prix")
    shown = ct.render(t, vals, include_omitted=True)
    assert next(c for c in shown if c["omitted"])["heading"] == "Pénalités de retard"


def test_an_unfinished_form_reports_no_absence_yet():
    t = ct.get_template("cdd-chantier")
    a = ct.assess(t, {})
    assert {i["status"] for i in a["checklist"]["items"]} == {"pending"}
    assert a["findings"] == [] and a["errors"] == [] and not a["complete"]


@pytest.mark.parametrize("template_id,expected", [
    ("cdd-chantier", {"CHK-cdd-chantier-motif", "CHK-cdd-chantier-duree",
                      "LIM-cdd-chantier-essai_mois", "LIM-cdd-chantier-amplitude"}),
    ("sous-traitance-btp", {"CHK-sous-traitance-btp-signataire", "CHK-sous-traitance-btp-penalites",
                            "CHK-sous-traitance-btp-garanties"}),
])
def test_each_risky_example_gets_exactly_its_known_findings(template_id, expected):
    t = ct.get_template(template_id)
    vals = {f.key: f.default for f in t.fields} | t.examples["a_risques"].values
    assert ct.validate_values(t, vals) == []
    a = ct.assess(t, vals)
    assert {f["finding_id"] for f in a["findings"]} == expected
    from app.services.compliance_check import ComplianceFinding
    for f in a["findings"]:
        ComplianceFinding(**f)
    result = ct.rule_check_result(t, a["findings"], a["checklist"], ai_review=False)
    assert result["recommendation"] == "REVIEW_REQUIRED" and result["compliance_score"] < 0.7
    assert "L'analyse IA n'a pas été lancée" in result["executive_summary"]


def test_a_compliant_example_scores_full_and_says_what_was_checked():
    t = ct.get_template("cdd-chantier")
    a = ct.assess(t, _values(t))
    result = ct.rule_check_result(t, a["findings"], a["checklist"], ai_review=True)
    assert result["compliance_score"] == 1.0 and result["risks"] == []
    assert "2/2 mentions obligatoires" in result["executive_summary"]
    assert "en cours" in result["executive_summary"]


def test_each_field_shows_the_articles_that_require_it():
    t = ct.get_template("cdd-chantier")
    arts = {f.key: [a["article_id"] for a in ct.field_articles(t, f)] for f in t.fields}
    assert arts["motif"] == ["DZ-LOI-90-11-art-12"]
    assert arts["essai_mois"] == ["DZ-LOI-90-11-art-18"]
    assert arts["salarie"] == []


@pytest.mark.parametrize("template_id", sorted(ct.contract_templates()))
def test_hover_text_is_the_stored_article_text(template_id):
    t = ct.get_template(template_id)
    texts = ct.article_texts(t)
    for ref in ct._all_refs(t):
        assert ref.article_id in texts
        stored = next(a for a in LAWS[ref.law_id].articles if a.number == ref.number)
        shown = texts[ref.article_id]["text"].strip("… ")
        assert any(shown[:60] in (x or "") for x in (stored.text_fr, stored.text_ar))
        if ref.quote:
            assert normalize(ref.quote) in normalize(texts[ref.article_id]["text"])


def test_the_template_repairs_its_own_findings_without_a_model():
    t = ct.get_template("cdd-chantier")
    vals = {f.key: f.default for f in t.fields} | t.examples["a_risques"].values
    a = ct.assess(t, vals)
    by_clause = {}
    for f in a["findings"]:
        by_clause.setdefault(f["affected_clauses"][0]["heading"], []).append(f)
    fixed = {}
    for heading, findings in by_clause.items():
        fix = ct.propose_fix(t, vals, heading, findings)
        assert fix, heading
        assert fix["addressed_finding_ids"] == [f["finding_id"] for f in findings]
        fixed[heading] = fix["text"]
    # Re-checked, the repaired clauses pass.
    clauses = [C(c["clause_id"], c["heading"], fixed.get(c["heading"], c["text"])) for c in ct.render(t, vals)]
    checklist, findings = ct.check_contract(clauses, "Employment")
    assert findings == [] and checklist["present"] == 2
    assert "1 mois" in next(v for k, v in fixed.items() if "essai" in k)


def test_a_vague_cdd_reason_is_flagged_with_articles_12_and_14():
    clauses = [
        C("1", "Article 1", "Batimed SPA engage M. X par contrat à durée déterminée."),
        C("2", "Article 2 — Motif", "Le présent contrat est conclu pour les besoins du service."),
        C("3", "Article 3 — Durée", "Le contrat prend fin le 30/06/2027."),
    ]
    checklist, findings = ct.check_contract(clauses, "Employment")
    statuses = {i["element_id"]: i["status"] for i in checklist["items"]}
    assert statuses == {"motif": "vague", "duree": "present"}
    [f] = findings
    assert f["affected_clauses"][0]["clause_id"] == "2"
    assert [r["article_id"] for r in f["law_references"]] == ["DZ-LOI-90-11-art-12", "DZ-LOI-90-11-art-14"]
    assert f["finding_type"] == "weak_provision" and f["severity"] == "high"


def test_a_subcontract_missing_mentions_gets_one_finding_each():
    clauses = [
        C("1", "Article 1 — Parties", "Entre Batimed SPA et SARL Faïence, dont le siège est à Boufarik, "
                                     "représentée par M. Ali. Contrat de sous-traitance."),
        C("2", "Article 2 — Objet", "Travaux de carrelage pour un montant de 38 500 000 DA."),
        C("3", "Article 3 — Délai", "Délai de 5 mois. Paiement à 60 jours."),
        C("4", "Article 4 — Réception", "Réception provisoire contradictoire."),
        C("5", "Article 5 — Litiges", "Tout litige est porté devant le tribunal de Blida."),
    ]
    checklist, findings = ct.check_contract(clauses, "Commercial")  # mislabelled by the classifier
    assert checklist["template_id"] == "sous-traitance-btp"
    missing = {i["element_id"] for i in checklist["items"] if i["status"] == "missing"}
    assert missing == {"signataire", "penalites", "garanties"}
    assert {f["finding_id"] for f in findings} == {f"CHK-sous-traitance-btp-{m}" for m in missing}
    assert all(f["law_references"][0]["article_id"] == "DZ-DP-15-247-art-144" for f in findings)


def test_findings_are_valid_compliance_findings():
    from app.services.compliance_check import ComplianceFinding
    clauses = [C("1", "Article 1", "Contrat à durée déterminée pour les besoins du service.")]
    _, findings = ct.check_contract(clauses, "Employment")
    assert findings
    for f in findings:
        ComplianceFinding(**f)


def test_a_contract_no_template_covers_has_no_checklist():
    assert ct.check_contract([C("1", "Article 1", "Bail commercial d'un local à Alger.")], "Real Estate") == (None, [])


def test_a_data_processor_is_not_a_works_subcontractor():
    clauses = [C("7", "Article 7", "Le sous-traitant effectue toute rectification sous trente (30) jours.")]
    assert ct.check_contract(clauses, None) == (None, [])

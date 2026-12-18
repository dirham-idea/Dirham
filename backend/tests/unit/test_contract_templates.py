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


@pytest.mark.parametrize("template_id", sorted(ct.load_templates()))
def test_every_cited_article_exists_and_every_quote_is_verbatim(template_id):
    t = ct.get_template(template_id)
    for ref in _refs(t):
        law = LAWS.get(ref.law_id)
        assert law, f"{ref.law_id} is not in the law library"
        article = next((a for a in law.articles if a.number == ref.number), None)
        assert article, f"{ref.article_id} is not in the law library"
        if ref.quote:
            assert normalize(ref.quote) in normalize(article.text_fr or article.text_ar or ""), ref.article_id


def test_both_demo_templates_ship():
    assert {"cdd-chantier", "sous-traitance-btp"} <= set(ct.load_templates())


def _values(t, **extra):
    vals = {f.key: f.default for f in t.fields}
    vals.update({"salarie": "Karim Benali", "salarie_naissance": "1990-03-02", "salarie_adresse": "Blida",
                 "date_debut": "2027-01-04", "date_fin": "2027-06-30", "sous_traitant": "SARL Carrelage Ziani",
                 "sous_traitant_siege": "Boufarik", "signataire": "M. Ziani Farid"})
    vals.update(extra)
    return vals


@pytest.mark.parametrize("template_id", sorted(ct.load_templates()))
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


def test_render_tags_each_clause_with_the_articles_it_rests_on():
    t = ct.get_template("cdd-chantier")
    motif = next(c for c in ct.render(t, _values(t)) if "motif" in c["elements"])
    assert "DZ-LOI-90-11-art-12" in [a["article_id"] for a in motif["articles"]]


def test_trial_period_over_the_legal_maximum_is_refused_with_its_article():
    t = ct.get_template("cdd-chantier")
    errors = ct.validate_values(t, _values(t, essai_mois=12))
    assert [e.key for e in errors] == ["essai_mois"]
    assert errors[0].article_id == "DZ-LOI-90-11-art-18"
    assert errors[0].quote


def test_missing_required_field_and_reversed_dates_are_refused():
    t = ct.get_template("cdd-chantier")
    errors = ct.validate_values(t, _values(t, salarie="", date_fin="2026-01-01"))
    assert {e.key for e in errors} == {"salarie", "date_fin"}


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

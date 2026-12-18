"""The law domain registry (FR-FIELD-01, #48)."""
import pytest
from pydantic import ValidationError

from app.services import law_library as lib
from app.services.law_domains import DomainRegistry, load_registry, registry


def _domains(*extra, base=True):
    out = [{"slug": "civil", "name": "Civil", "is_base": base}]
    return {"domains": out + list(extra)}


def test_the_shipped_registry_is_valid():
    reg = load_registry()
    assert reg.slugs == ["civil", "labor", "commercial", "procurement", "data"]
    assert reg.base.slug == "civil"
    assert reg.get("labor").facts_schema == "EmploymentFacts"


@pytest.mark.parametrize("data, message", [
    (_domains({"slug": "civil", "name": "Again"}), "duplicate domain slugs ['civil']"),
    (_domains({"slug": "labor", "name": "Labor", "is_base": True}), "exactly one base domain"),
    (_domains(base=False), "exactly one base domain is required, found none"),
    (_domains({"slug": "labor", "name": "L", "default_for_categories": ["Sports"]}), "unknown contract categories ['Sports']"),
    (_domains({"slug": "labor", "name": "L", "law_reference_patterns": ["loi (90-11"]}), "not a valid regex"),
    (_domains({"slug": "Labor Law", "name": "L"}), "must be lowercase"),
    (_domains({"slug": "labor", "name": "L", "keywords": {"de": ["Arbeit"]}}), "must be fr, ar or en"),
])
def test_invalid_registries_are_rejected(data, message):
    with pytest.raises(ValidationError, match=message.replace("[", r"\[").replace("]", r"\]").replace("(", r"\(")):
        DomainRegistry.model_validate(data)


def test_category_maps_to_base_plus_default_domains():
    reg = registry()
    assert reg.domains_for_category("Employment") == ["civil", "labor"]
    assert reg.domains_for_category("Procurement") == ["civil", "procurement"]
    assert reg.domains_for_category("Real Estate") == ["civil"]
    assert reg.domains_for_category(None) == ["civil"]


def test_every_registered_category_is_a_contract_category():
    # each default category lands in exactly one specialist domain
    seen = [c for d in registry().domains for c in d.default_for_categories]
    assert len(seen) == len(set(seen))


def _law(**overrides):
    data = {
        "law_id": "DZ-90-11", "domain": "labor", "kind": "loi", "number": "90-11", "jo_ref": "JO n°17",
        "source_url_fr": "https://www.joradp.dz/F.pdf",
        "articles": [{"number": 1, "text_fr": "Texte 1"}, {"number": 2, "text_fr": "Texte 2", "also_domains": ["data"]}],
    }
    data.update(overrides)
    return lib.LawSource.model_validate(data)


def test_a_law_must_name_a_registered_domain():
    with pytest.raises(ValidationError, match="unknown law domain 'tax'"):
        _law(domain="tax")
    with pytest.raises(ValidationError, match="Field required"):
        lib.LawSource.model_validate({k: v for k, v in _law().model_dump().items() if k != "domain"})


def test_an_article_can_only_add_registered_domains():
    with pytest.raises(ValidationError, match="unknown law domain 'sports'"):
        _law(articles=[{"number": 1, "text_fr": "x", "also_domains": ["sports"]}])


def test_domains_reach_the_graph_and_the_vectors():
    law = _law()
    statements = lib.graph_statements(law)
    law_query, law_params = statements[0]
    assert "IN_DOMAIN" in law_query and law_params["domain"] == "labor" and law_params["props"]["domain"] == "labor"
    articles = next(p for q, p in statements if "articles" in p)["articles"]
    assert [a["props"]["domains"] for a in articles] == [["labor"], ["labor", "data"]]
    assert [p.payload["domains"] for p in lib.passages(law)] == [["labor"], ["labor", "data"]]


def test_keyword_domains_join_on_specific_phrases_or_law_references_only():
    reg = registry()
    assert reg.domains_for_contract("Commercial", ["Le Prestataire traite les données personnelles du Client."]) == [
        "civil", "commercial", "data"]
    assert reg.domains_for_contract(None, ["Conformément à la loi n° 18-07."]) == ["civil", "data"]
    assert reg.domains_for_contract(None, ["يلتزم المسؤول عن المعالجة بحماية المعطيات."]) == ["civil", "data"]
    # a lone "traitement"/"transfert", or a date that looks like a law number, is not a data clause
    assert reg.domains_for_contract("Commercial", ["Le traitement des réclamations et le transfert de propriété."]) == [
        "civil", "commercial"]
    assert reg.domains_for_contract(None, ["Signé à Alger le 18-07-2024."]) == ["civil"]


def test_a_category_domain_joins_only_on_an_explicit_legal_reference():
    reg = registry()
    # A data-hosting contract that subcontracts is not under procurement law.
    hosting = ["Le Prestataire peut sous-traiter tout ou partie des prestations.",
               "Le Prestataire traite les données personnelles des clients du Client."]
    assert reg.domains_for_contract("Commercial", hosting) == ["civil", "commercial", "data"]
    # A subcontract under a public contract is.
    works = ["Le présent contrat de sous-traitance s'inscrit dans le marché public de réalisation de 120 logements."]
    assert reg.domains_for_contract("Commercial", works) == ["civil", "commercial", "procurement"]
    # A worker or a salary named in passing does not make it an employment contract.
    assert reg.domains_for_contract("Commercial", ["Le personnel du sous-traitant reste salarié de son employeur."]) == [
        "civil", "commercial"]
    assert reg.domains_for_contract("Commercial", ["Conformément à la loi n° 90-11."]) == ["civil", "commercial", "labor"]
    # A date is not a law number.
    assert reg.domains_for_contract("Commercial", ["Fait à Oran le 23-12-2026."]) == ["civil", "commercial"]

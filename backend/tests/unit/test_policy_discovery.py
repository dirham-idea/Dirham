"""Deterministic parts of web policy discovery (FR-POL-05); search, fetch
and the agent are stubbed at their boundaries."""
import pytest

from app.exceptions import LLMTimeout, LLMUnavailable, WebSearchUnavailable
from app.services import policy_discovery as pd
from app.services.policy_discovery import (
    DiscoveredClause,
    DiscoveredPolicies,
    DiscoveredPolicy,
    SearchHit,
    Source,
    rank_hits,
    verify_candidates,
)


def _hit(url: str) -> SearchHit:
    return SearchHit(url=url, title=url)


# ---- FR-POL-06: official hosts only -------------------------------------------

def test_allowed_patterns_by_country_name_or_code_and_eu_for_members():
    assert pd.allowed_patterns("Algeria") == ["joradp.dz", "*.gov.dz", "mjustice.dz"]
    assert pd.allowed_patterns("DE")[:2] == ["gesetze-im-internet.de", "*.bund.de"]
    assert "eur-lex.europa.eu" in pd.allowed_patterns("Germany")  # EU member
    assert "eur-lex.europa.eu" not in pd.allowed_patterns("Algeria")
    assert pd.allowed_patterns("Qatar") == [] and pd.allowed_patterns("Atlantis") == []


@pytest.mark.parametrize("url, ok", [
    ("https://www.legifrance.gouv.fr/loda/id/X", True),
    ("https://legifrance.gouv.fr/x", True),
    ("https://travail-emploi.gouv.fr/x", True),
    ("https://legifrance.gouv.fr.evil.com/x", False),
    ("https://notlegifrance.gouv.fr.evil.com/x", False),
    ("https://evilgouv.fr/x", False),
    ("https://gouv.fr.example.org/x", False),
    ("ftp://legifrance.gouv.fr/x", False),
    ("", False),
])
def test_host_allowlist_rejects_lookalike_hosts(url, ok):
    assert pd.host_allowed(url, pd.allowed_patterns("France")) is ok


def test_rank_drops_non_allowlisted_hits_and_caps_per_host():
    pats = pd.allowed_patterns("Algeria")
    ranked = rank_hits([
        _hit("https://lawfirm.dz/blog"),
        _hit("https://www.joradp.dz/FTP/jo-francais/2018/F2018034.pdf"),
        _hit("https://www.joradp.dz/FTP/jo-francais/2018/F2018035.pdf"),
        _hit("https://www.joradp.dz/FTP/jo-francais/2018/F2018036.pdf"),
        _hit("https://www.mtess.gov.dz/fr/loi"),
        _hit("https://www.joradp.dz/FTP/jo-francais/2018/F2018034.pdf/"),
    ], pats)
    assert [h.url for h in ranked] == [
        "https://www.joradp.dz/FTP/jo-francais/2018/F2018034.pdf",
        "https://www.joradp.dz/FTP/jo-francais/2018/F2018035.pdf",
        "https://www.mtess.gov.dz/fr/loi",
    ]


def test_rank_caps_the_number_of_sources():
    pats = ["*.gov.dz"]
    ranked = rank_hits([_hit(f"https://s{i}.gov.dz/x") for i in range(20)], pats)
    assert len(ranked) == pd.MAX_SOURCES


def test_queries_use_site_and_the_countrys_languages():
    qs = pd._queries("Employment & Labor", "Algeria", pd.allowed_patterns("Algeria"))
    assert "relations de travail loi site:joradp.dz" in qs and "علاقات العمل قانون site:joradp.dz" in qs
    assert len(qs) <= pd.MAX_QUERIES
    assert any("Gesetz site:gesetze-im-internet.de" in q for q in pd._queries("Tax", "Germany", pd.allowed_patterns("Germany")))


def test_search_raises_when_every_query_errors(monkeypatch):
    def boom(query):
        raise RuntimeError("202 Ratelimit")
    monkeypatch.setattr(pd, "_ddg_text", boom)
    with pytest.raises(WebSearchUnavailable):
        pd.search_sources("Data Protection", "Germany")


def test_search_with_no_results_is_an_empty_answer_not_an_error(monkeypatch):
    monkeypatch.setattr(pd, "_ddg_text", lambda q: [])
    assert pd.search_sources("Data Protection", "Germany") == []


def test_search_for_a_country_without_sources_does_not_search(monkeypatch):
    monkeypatch.setattr(pd, "_ddg_text", lambda q: (_ for _ in ()).throw(AssertionError("searched")))
    assert pd.search_sources("Labor", "Qatar") == []


def test_search_survives_one_failing_query_and_keeps_only_official_hits(monkeypatch):
    calls = {"n": 0}

    def flaky(query):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("timeout")
        return [{"href": f"https://s{calls['n']}.gov.dz/x", "title": "T", "body": "b"},
                {"href": "https://blog.example.com/x", "title": "B", "body": "b"}]
    monkeypatch.setattr(pd, "_ddg_text", flaky)
    hits = pd.search_sources("Tax", "Algeria")
    assert hits and all(h.url.endswith(".gov.dz/x") for h in hits)


def test_fetch_skips_unreadable_pages(monkeypatch):
    monkeypatch.setattr(pd, "_fetch_one", lambda h, field="": None if "bad" in h.url else Source(h.url, h.title, "text"))
    sources = pd.fetch_sources([_hit("https://ok.gov.dz"), _hit("https://bad.gov.dz")], "Labor")
    assert [s.url for s in sources] == ["https://ok.gov.dz"]
    assert pd.fetch_sources([]) == []


# ---- PDF and passage selection ------------------------------------------------

def _pdf(lines):
    """A minimal one-page PDF with a Helvetica text layer."""
    content = "BT /F1 11 Tf 40 760 Td 14 TL " + " ".join(f"({line}) Tj T*" for line in lines) + " ET"
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(content)} >>\nstream\n{content}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = "%PDF-1.4\n", []
    for i, obj in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{obj}\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n" + "".join(f"{o:010d} 00000 n \n" for o in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF"
    return out.encode("latin-1")


def test_pdf_text_reads_the_text_layer():
    text = pd.pdf_text(_pdf(["Article 39 - Le sous-traitant agit sous instruction.", "Article 40 - Securite."]))
    assert "Article 39" in text and "sous-traitant agit sous instruction" in text


def test_pdf_text_of_garbage_is_empty_not_an_error():
    assert pd.pdf_text(b"not a pdf") == ""


ARTICLES = (
    "Sommaire: titres et chapitres.\n"
    "Article 1er. La présente loi fixe les règles de protection des données à caractère personnel.\n"
    "Article 2. Les marchés publics sont passés selon les procédures prévues.\n"
    "Art. 3. Le traitement des données personnelles exige le consentement de la personne concernée.\n"
    "المادة 4. يخضع العقد للقانون الجزائري.\n"
)


def test_split_passages_on_article_headers():
    parts = pd.split_passages(ARTICLES)
    assert parts[0].startswith("Sommaire") and parts[1].startswith("Article 1er")
    assert parts[3].startswith("Art. 3") and parts[4].startswith("المادة 4")


def test_select_passages_keeps_the_relevant_articles_in_page_order_within_budget():
    picked = pd.select_passages(ARTICLES, "Données personnelles", budget=200)
    assert "Article 1er" in picked and "Art. 3" in picked
    assert "marchés publics" not in picked and len(picked) <= 200 + 4
    assert picked.index("Article 1er") < picked.index("Art. 3")


def test_select_passages_without_headers_falls_back_to_paragraphs():
    text = "\n\n".join(f"Paragraphe {i}. " + "texte " * 60 for i in range(10))
    assert len(pd.select_passages(text, "Tax", budget=1000)) <= 1000


# ---- FR-POL-07: verbatim excerpts ---------------------------------------------

PAGE = "Article 39. Le sous-traitant n’agit que sous la seule instruction du responsable du traitement."


@pytest.mark.parametrize("excerpt, ok", [
    ("Le sous-traitant n’agit que sous la seule instruction du responsable", True),
    ("le  SOUS-TRAITANT n'agit que sous la seule instruction du responsable", True),  # case, spaces, apostrophe
    ("Le sous traitant n’agit que sous la seule instruction du responsable", False),  # a word changed
    ("Le sous-traitant agit librement selon sa propre appréciation du contrat.", False),
    ("sous la seule instruction", False),  # too short
    ("", False),
])
def test_excerpt_verification(excerpt, ok):
    assert pd.excerpt_on_page(excerpt, PAGE) is ok


def test_excerpt_verification_ignores_accents():
    assert pd.excerpt_on_page("Le sous-traitant n’agit que sous la seule instruction du responsable du traitement",
                              PAGE.replace("é", "e"))


BDSG_PAGE = "§ 26 Datenverarbeitung für Zwecke des Beschäftigungsverhältnisses. Personenbezogene Daten von Beschäftigten dürfen nur verarbeitet werden, wenn dies erforderlich ist."
SOURCES = [Source(url="https://www.gesetze-im-internet.de/bdsg_2018/", title="BDSG", text="...", full_text=BDSG_PAGE,
                  retrieved_at="2026-12-18T10:00:00+00:00")]
EXCERPT = "Personenbezogene Daten von Beschäftigten dürfen nur verarbeitet werden"


def _policy(source_url: str, clauses=None, name="BDSG") -> DiscoveredPolicy:
    if clauses is None:
        clauses = [DiscoveredClause(title="Lawful basis", text="Process data only with a lawful basis.",
                                    source_excerpt=EXCERPT, article_ref="§ 26")]
    return DiscoveredPolicy(name=name, description="Federal act.", source_url=source_url, clauses=clauses)


def test_verify_keeps_grounded_candidates_shaped_for_bulk_create():
    [c] = verify_candidates([_policy("https://WWW.gesetze-im-internet.de/bdsg_2018")], SOURCES, "Data Protection", "Germany")
    assert c["source_url"] == SOURCES[0].url  # the fetched URL, not the model's spelling
    assert c["source_title"] == "BDSG"
    assert c["country"] == "Germany" and c["policy_type"] == "Data Protection"
    assert c["clauses"] == [{
        "title": "Lawful basis", "text": "Process data only with a lawful basis.", "source_excerpt": EXCERPT,
        "article_ref": "§ 26", "source_url": SOURCES[0].url, "retrieved_at": "2026-12-18T10:00:00+00:00",
    }]


def test_verify_drops_clauses_whose_excerpt_is_not_on_the_page_and_empty_policies():
    off_page = DiscoveredClause(title="Fines", text="Fines up to 50,000 EUR.", source_excerpt="Ein Bußgeld bis zu fünfzigtausend Euro wird verhängt.")
    no_excerpt = DiscoveredClause(title="Erasure", text="Erase on request.")
    kept = DiscoveredClause(title="Lawful basis", text="Only when necessary.", source_excerpt=EXCERPT)
    [c] = verify_candidates([_policy(SOURCES[0].url, clauses=[off_page, no_excerpt, kept])], SOURCES, "Data Protection", "Germany")
    assert [x["title"] for x in c["clauses"]] == ["Lawful basis"]
    assert verify_candidates([_policy(SOURCES[0].url, clauses=[off_page])], SOURCES, "Data Protection", "Germany") == []


def test_verify_drops_candidates_citing_unfetched_urls():
    assert verify_candidates([_policy("https://invented.example/law")], SOURCES, "Data Protection", "Germany") == []


def test_verify_drops_candidates_without_usable_clauses_or_name():
    empty = _policy(SOURCES[0].url, clauses=[DiscoveredClause(title=" ", text="x")])
    nameless = _policy(SOURCES[0].url, name="  ")
    assert verify_candidates([empty, nameless], SOURCES, "Data Protection", "Germany") == []


class _Agent:
    def __init__(self, result=None, error=None):
        self.result, self.error = result, error

    def run(self, prompt):
        if self.error:
            raise self.error
        return type("R", (), {"content": self.result})()


def test_draft_maps_agent_errors_to_typed_llm_errors(monkeypatch):
    monkeypatch.setattr(pd, "create_policy_discovery_agent", lambda: _Agent(error=TimeoutError("slow")))
    with pytest.raises(LLMTimeout):
        pd.draft_policies("Data Protection", "Germany", SOURCES)
    monkeypatch.setattr(pd, "create_policy_discovery_agent", lambda: _Agent(error=ConnectionError("down")))
    with pytest.raises(LLMUnavailable):
        pd.draft_policies("Data Protection", "Germany", SOURCES)


def test_draft_rejects_unstructured_output(monkeypatch):
    monkeypatch.setattr(pd, "create_policy_discovery_agent", lambda: _Agent(result="just some text"))
    with pytest.raises(Exception) as err:
        pd.draft_policies("Data Protection", "Germany", SOURCES)
    assert err.value.__class__.__name__ == "LLMInvalidOutput"


def test_draft_returns_the_structured_policies(monkeypatch):
    out = DiscoveredPolicies(policies=[_policy(SOURCES[0].url)])
    monkeypatch.setattr(pd, "create_policy_discovery_agent", lambda: _Agent(result=out))
    assert pd.draft_policies("Data Protection", "Germany", SOURCES) == out.policies


def test_discovery_agent_uses_brev_with_ollama_fallback(monkeypatch):
    # AGENTS.md: every agent goes through agent_model_kwargs, so a Brev outage
    # falls back to local Ollama instead of failing discovery outright.
    from app.config import settings
    from app.services import llm

    monkeypatch.setattr(settings, "LLM_PROVIDER", "brev")
    monkeypatch.setattr(settings, "LLM_FALLBACK_PROVIDER", "ollama")
    monkeypatch.setattr(settings, "BREV_LLM_BASE_URL", "http://brev.test/v1")
    monkeypatch.setattr(settings, "BREV_LLM_API_KEY", "test-key")
    monkeypatch.setattr(llm, "_probe_brev_reachable", lambda: True)

    agent = pd.create_policy_discovery_agent()

    assert agent.model.id == settings.BREV_LLM_MODEL
    assert agent.fallback_config is not None and agent.fallback_config.on_error


def test_library_laws_are_sources_even_when_the_web_search_finds_nothing(monkeypatch):
    monkeypatch.setattr(pd, "_ddg_text", lambda q: [])
    hits = pd.search_sources("Employment & Labor", "Algeria")
    assert [h.url for h in hits] == ["https://www.joradp.dz/FTP/jo-francais/1990/F1990017.pdf"]
    assert "90-11" in hits[0].title


def test_library_sources_survive_a_failing_web_search(monkeypatch):
    def boom(query):
        raise RuntimeError("202 Ratelimit")
    monkeypatch.setattr(pd, "_ddg_text", boom)
    assert {h.url for h in pd.search_sources("Procurement", "Algeria")} == {
        "https://www.joradp.dz/FTP/jo-francais/2015/F2015050.pdf",
        "https://www.joradp.dz/FTP/jo-francais/2023/F2023051.pdf",
    }


def test_library_sources_need_a_mapped_field(monkeypatch):
    assert pd.library_hits("Tax", "Algeria") == []
    assert pd.library_hits("Employment & Labor", "Qatar") == []


def test_a_library_source_is_read_from_the_library_not_fetched(monkeypatch):
    monkeypatch.setattr(pd.httpx, "Client", lambda *a, **k: (_ for _ in ()).throw(AssertionError("fetched")))
    [hit] = pd.library_hits("Employment & Labor", "Algeria")
    [source] = pd.fetch_sources([hit], "Employment & Labor")
    assert source.url == hit.url and "Art. 12." in source.full_text


def test_fields_are_searched_in_the_sources_languages():
    qs = pd._queries("Anti-Money Laundering", "Algeria", pd.allowed_patterns("Algeria"))
    assert "blanchiment d'argent loi site:joradp.dz" in qs and "تبييض الأموال قانون site:joradp.dz" in qs
    # A field with no known terms is searched as given.
    assert pd.field_term("Space Mining", "loi") == "Space Mining"

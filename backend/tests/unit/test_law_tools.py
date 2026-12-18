"""Ask the law (FR-LAW-11, #28): the chat's law tools and the citation check.
Qdrant and retrieval are stubbed; no embedder or model runs."""
from types import SimpleNamespace

import pytest

from app.config import settings
from app.services import law_tools
from app.services.mcp_identity import McpIdentity

ME = McpIdentity(user_id="u1", email="u1@example.com")

ART7_FR = "Le traitement des données à caractère personnel ne peut être effectué qu'avec le consentement exprès de la personne concernée."
ART7_AR = "لا يمكن القيام بمعالجة المعطيات ذات الطابع الشخصي إلا بالموافقة الصريحة للشخص المعني."


def _payload(lang, text, **kw):
    return {
        "article_id": "DZ-LOI-18-07-art-7", "law_id": "DZ-LOI-18-07", "number": 7, "label": "7",
        "lang": lang, "text": text, "in_force": True, "wording_of": None, "amended_by": [],
        "law_title": f"Loi 18-07 ({lang})", "jo_ref": "JO n°34 du 2018-06-10", "nature": "imperative",
        "review_status": "machine_verified", "source_url": f"https://jo/{lang}.pdf#page=11", **kw,
    }


def test_points_of_one_article_merge_into_one_entry_with_both_languages():
    merged = law_tools.merge_article_points([
        _payload("fr", ART7_FR),
        _payload("ar", ART7_AR),
        {**_payload("fr", "Le responsable…"), "article_id": "DZ-LOI-18-07-art-44", "label": "44"},
    ])
    assert [m["article_id"] for m in merged] == ["DZ-LOI-18-07-art-7", "DZ-LOI-18-07-art-44"]
    first = merged[0]
    assert first["text_fr"] == ART7_FR and first["text_ar"] == ART7_AR
    assert first["source_url_ar"] == "https://jo/ar.pdf#page=11"
    assert first["law_title"] == "Loi 18-07 (fr)" and first["article"] == "7"


def test_the_model_gets_long_articles_cut_but_the_session_keeps_the_whole_text():
    long_text = "mot " * 1000
    article = law_tools.merge_article_points([_payload("fr", long_text)])[0]
    result = {"articles": [article]}
    session = law_tools.CitationSession()
    session.record("search_law", result)

    shown = law_tools.for_model("search_law", result)
    assert len(shown["articles"][0]["text_fr"]) < len(long_text)
    assert session.articles["DZ-LOI-18-07-art-7"]["text_fr"] == long_text


def _session():
    s = law_tools.CitationSession()
    s.record("search_law", {"articles": law_tools.merge_article_points([_payload("fr", ART7_FR), _payload("ar", ART7_AR)])})
    s.record("search_journal", {"texts": [{"text_id": "JO-118827", "excerpt": "Loi n° 25-11 du 24 juillet 2025 modifiant et complétant la loi n° 18-07"}]})
    return s


def test_a_citation_with_its_real_words_is_verified_and_carries_the_article():
    answer = "L'article 7 de la loi 18-07 l'interdit [[DZ-LOI-18-07-art-7: « ne peut être effectué qu'avec le consentement exprès de la personne concernée »]]."
    [c] = law_tools.verify_answer(answer, _session())
    assert c.verified and c.id == "DZ-LOI-18-07-art-7"
    assert c.source["text_fr"] == ART7_FR


def test_an_arabic_quote_is_checked_against_the_arabic_text():
    [c] = law_tools.verify_answer("[[DZ-LOI-18-07-art-7: بالموافقة الصريحة للشخص المعني]]", _session())
    assert c.verified


def test_an_article_no_tool_returned_is_unverified():
    [c] = law_tools.verify_answer("Voir [[DZ-LOI-90-11-art-20]].", _session())
    assert not c.verified and c.reason == "not returned by a law tool this turn" and c.source is None


def test_a_quote_not_in_the_article_is_unverified_and_shows_no_article():
    [c] = law_tools.verify_answer("[[DZ-LOI-18-07-art-7: « le consentement peut être tacite pour tout traitement »]]", _session())
    assert not c.verified and c.reason == "quote not found in the official text" and c.source is None


def test_a_journal_text_and_a_bare_marker_are_verified_once_each():
    answer = "[[JO-118827]] puis [[DZ-LOI-18-07-art-7]] et encore [[DZ-LOI-18-07-art-7]]."
    cites = law_tools.verify_answer(answer, _session())
    assert [(c.id, c.verified) for c in cites] == [("JO-118827", True), ("DZ-LOI-18-07-art-7", True)]


def test_an_answer_without_markers_has_no_citations():
    assert law_tools.verify_answer("La bibliothèque ne couvre pas cette question.", _session()) == []


# --- tools against a stubbed Qdrant ------------------------------------------------

class _Qdrant:
    def __init__(self, collections=(), count=0, scroll=()):
        self._collections, self._count, self._scroll = collections, count, list(scroll)
        self.scroll_filter = None

    async def get_collections(self):
        return SimpleNamespace(collections=[SimpleNamespace(name=n) for n in self._collections])

    async def count(self, collection_name, exact):
        return SimpleNamespace(count=self._count)

    async def scroll(self, collection_name, scroll_filter, limit, with_payload, with_vectors):
        self.scroll_filter = scroll_filter
        return [SimpleNamespace(payload=p) for p in self._scroll], None


@pytest.fixture
def qdrant(monkeypatch):
    def install(client):
        monkeypatch.setattr(law_tools.TextDocumentProcessor, "_require_client", staticmethod(lambda: client))
        return client
    return install


async def test_search_law_says_not_covered_when_no_law_is_imported(qdrant):
    qdrant(_Qdrant(collections=[settings.LAW_COLLECTION], count=0))
    result = await law_tools.search_law(ME, "consentement")
    assert result["articles"] == [] and result["note"].startswith(law_tools.NOT_COVERED)


async def test_search_law_rejects_an_unknown_domain_without_searching(qdrant):
    qdrant(_Qdrant())
    result = await law_tools.search_law(ME, "x", domain="astrology")
    assert result["articles"] == [] and "Unknown law domain" in result["note"]


def _conditions(f):
    return {c.key: getattr(c.match, "value", None) or getattr(c.match, "any", None) for c in f.must}


async def test_search_law_searches_articles_in_force_of_the_domain(qdrant, monkeypatch):
    qdrant(_Qdrant(collections=[settings.LAW_COLLECTION], count=10))
    seen = {}

    async def fake_retrieve(client, collection, text, text_of, query_filter=None, top_k=None, **kw):
        seen.update(collection=collection, filter=query_filter)
        hits = [SimpleNamespace(point=SimpleNamespace(payload=_payload("fr", ART7_FR)), score=0.9)]
        return SimpleNamespace(hits=hits, reranked=True)

    monkeypatch.setattr(law_tools.retrieval, "retrieve", fake_retrieve)
    result = await law_tools.search_law(ME, "consentement", domain="data")
    assert seen["collection"] == settings.LAW_COLLECTION
    assert _conditions(seen["filter"]) == {"jurisdiction": settings.LAW_JURISDICTION, "in_force": True, "domains": ["data"]}
    assert [a["article_id"] for a in result["articles"]] == ["DZ-LOI-18-07-art-7"]

    await law_tools.search_law(ME, "consentement", include_repealed=True)
    assert "in_force" not in _conditions(seen["filter"])


async def test_get_law_article_looks_up_one_id_in_both_languages(qdrant):
    client = qdrant(_Qdrant(collections=[settings.LAW_COLLECTION], count=10,
                            scroll=[_payload("fr", ART7_FR), _payload("ar", ART7_AR)]))
    result = await law_tools.get_law_article(ME, "DZ-LOI-18-07-art-7")
    assert _conditions(client.scroll_filter) == {"article_id": "DZ-LOI-18-07-art-7"}
    assert result["article"]["text_ar"] == ART7_AR


async def test_get_law_article_reports_an_unknown_id(qdrant):
    qdrant(_Qdrant(collections=[settings.LAW_COLLECTION], count=10, scroll=[]))
    result = await law_tools.get_law_article(ME, "DZ-LOI-99-99-art-1")
    assert result["article"] is None and "No article" in result["note"]


async def test_search_journal_says_when_the_corpus_is_not_loaded(qdrant):
    qdrant(_Qdrant(collections=[settings.LAW_COLLECTION], count=10))
    result = await law_tools.search_journal(ME, "loi 25-11")
    assert result["texts"] == [] and "not loaded" in result["note"]


def test_a_quote_matches_despite_stray_spaces_in_the_pdf_text():
    s = law_tools.CitationSession()
    s.record("get_law_article", {"article": {"article_id": "DZ-LOI-18-07-art-67",
        "text_fr": "Est puni d’un emprisonnement d’un (1) an à cinq (5) ans et d’une amende de 500.000 DA à 1.000. 000 DA, quiconque", "text_ar": None}})
    [c] = law_tools.verify_answer("[[DZ-LOI-18-07-art-67: « d'une amende de 500.000 DA à 1.000.000 DA, quiconque »]]", s)
    assert c.verified


def test_a_quote_that_drops_a_word_of_the_article_is_not_verified():
    s = law_tools.CitationSession()
    s.record("get_law_article", {"article": {"article_id": "DZ-LOI-18-07-art-7", "text_fr": None,
        "text_ar": "لا يمكن القيام بمعالجة المعطيات ذات الطابع الشخصي إلا بالموافقة الصريحة للشخص المعني."}})
    [c] = law_tools.verify_answer("[[DZ-LOI-18-07-art-7: إلا بالموافقة للشخص المعني]]", s)
    assert not c.verified

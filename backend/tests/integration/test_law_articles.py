"""GET /law/domains and GET /law/articles?domain= (FR-FIELD-01, #48), with
the graph stubbed at the driver."""
from types import SimpleNamespace

from app.api import law as law_api
from app.exceptions import LLMUnavailable
from tests.conftest import register

ARTICLE = {"article_id": "DZ-LOI-90-11-art-18", "law_id": "DZ-LOI-90-11", "number": 18, "domains": ["labor"],
           "in_force": True, "review_status": "draft", "text_fr": "La période d'essai…", "text_ar": None,
           "source_url_fr": "https://joradp.dz/F.pdf#page=4", "source_url_ar": None,
           "law_title_fr": "Relations de travail", "law_title_ar": None, "jo_ref": "JO n°17"}


class FakeDriver:
    def __init__(self, fail=False):
        self.params, self.fail = None, fail

    async def execute_query(self, query, params, database_=None):
        if self.fail:
            raise ConnectionError("neo4j went away")
        self.params = params
        return SimpleNamespace(records=[{"total": 1, "articles": [ARTICLE]}])


def _use(monkeypatch, driver):
    async def factory():
        return driver

    monkeypatch.setattr(law_api.LawGraph, "driver", factory)


async def test_requires_login(make_client):
    async with make_client() as anon:
        assert (await anon.get("/law/domains")).status_code == 401
        assert (await anon.get("/law/articles?domain=labor")).status_code == 401


async def test_lists_the_registered_domains(api):
    await register(api)
    body = (await api.get("/law/domains")).json()
    assert [d["slug"] for d in body["domains"]] == ["civil", "labor", "commercial", "procurement", "data"]
    assert body["domains"][0]["is_base"] is True and "keywords" not in body["domains"][0]


async def test_articles_of_a_domain(api, monkeypatch):
    driver = FakeDriver()
    _use(monkeypatch, driver)
    await register(api)
    res = await api.get("/law/articles?domain=labor&limit=10&offset=20")
    assert res.status_code == 200, res.text
    assert res.json() == {"domain": "labor", "total": 1, "offset": 20, "limit": 10, "articles": [ARTICLE]}
    assert driver.params == {"domain": "labor", "law_id": None, "offset": 20, "limit": 10}


async def test_unknown_domain_is_a_400_listing_the_known_ones(api, monkeypatch):
    _use(monkeypatch, FakeDriver())
    await register(api)
    res = await api.get("/law/articles?domain=tax")
    assert res.status_code == 400
    assert res.json()["error"]["extra_details"]["domains"] == ["civil", "labor", "commercial", "procurement", "data"]


async def test_a_down_graph_is_an_error_not_an_empty_domain(api, monkeypatch):
    _use(monkeypatch, FakeDriver(fail=True))
    await register(api)
    assert (await api.get("/law/articles?domain=data")).status_code == 502

    async def unreachable():
        raise LLMUnavailable("law graph unreachable")

    monkeypatch.setattr(law_api.LawGraph, "driver", unreachable)
    assert (await api.get("/law/articles?domain=data")).status_code == 502

"""services/law_graph.py (#23, FR-LAW-03): startup never fails because of
Neo4j, constraints are applied idempotently, callers get a typed error, and
health never leaks a credential. The driver is stubbed; the live check is
in the PR (a disposable Neo4j container)."""
import pytest

from app.config import settings
from app.exceptions import LLMUnavailable
from app.services.law_graph import CONSTRAINTS, LawGraph


class FakeDriver:
    def __init__(self, fail_connect=0):
        self.fail_connect = fail_connect  # how many connectivity checks fail first
        self.queries = []
        self.closed = False

    async def verify_connectivity(self):
        if self.fail_connect:
            self.fail_connect -= 1
            raise ConnectionRefusedError("bolt://neo4j:7687 refused (user neo4j)")

    async def execute_query(self, query, database_=None):
        self.queries.append((query, database_))

    async def close(self):
        self.closed = True


@pytest.fixture
def graph(monkeypatch):
    monkeypatch.setattr(settings, "NEO4J_PASSWORD", "s3cret-pw")
    monkeypatch.setattr(LawGraph, "_driver", None)
    monkeypatch.setattr(LawGraph, "_ready", False)
    monkeypatch.setattr(LawGraph, "_error", None)
    holder = {"driver": FakeDriver()}
    monkeypatch.setattr(LawGraph, "_build_driver", classmethod(lambda cls: holder["driver"]))
    return holder


async def test_init_connects_and_ensures_every_constraint(graph):
    assert await LawGraph.init() is True
    assert [q for q, _ in graph["driver"].queries] == CONSTRAINTS
    assert all(db == settings.NEO4J_DATABASE for _, db in graph["driver"].queries)
    assert all("IF NOT EXISTS" in q for q in CONSTRAINTS)
    assert {"law_id", "article_id"} <= {q.split()[2] for q in CONSTRAINTS}


async def test_unreachable_neo4j_does_not_fail_startup(graph):
    graph["driver"] = FakeDriver(fail_connect=1)
    assert await LawGraph.init() is False
    assert graph["driver"].queries == []


async def test_unconfigured_graph_is_disabled_without_connecting(graph, monkeypatch):
    monkeypatch.setattr(settings, "NEO4J_PASSWORD", None)
    graph["driver"] = None  # building a driver would fail the test
    assert await LawGraph.init() is False
    assert await LawGraph.health() == {"configured": False, "reachable": False, "error": "NEO4J_PASSWORD is not set"}


async def test_driver_retries_once_when_startup_missed_the_graph(graph):
    graph["driver"] = FakeDriver(fail_connect=1)
    await LawGraph.init()  # Neo4j still booting
    driver = await LawGraph.driver()  # it is up now
    assert driver is graph["driver"] and len(driver.queries) == len(CONSTRAINTS)


async def test_driver_raises_typed_error_when_graph_is_down(graph):
    graph["driver"] = FakeDriver(fail_connect=5)
    with pytest.raises(LLMUnavailable) as e:
        await LawGraph.driver()
    assert "Neo4j" in e.value.message and "s3cret" not in e.value.message


async def test_health_reports_reachability_without_credentials(graph):
    graph["driver"] = FakeDriver(fail_connect=1)
    down = await LawGraph.health()
    assert down == {"configured": True, "reachable": False, "error": "ConnectionRefusedError"}
    up = await LawGraph.health()
    assert up == {"configured": True, "reachable": True, "schema_ready": True}
    assert "s3cret" not in repr(down) + repr(up) and "bolt" not in repr(down) + repr(up)


async def test_close_resets_state(graph):
    await LawGraph.init()
    driver = graph["driver"]
    await LawGraph.close()
    assert driver.closed and LawGraph._driver is None and LawGraph._ready is False

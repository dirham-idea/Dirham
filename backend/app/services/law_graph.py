"""Neo4j connection for the law graph (FR-LAW-03, #23).

The graph holds law structure (jurisdictions, laws, versioned articles,
topics and the REFERS_TO / AMENDED_BY / REPEALED_BY / COVERS relations; see
docs/superpowers/specs/2026-12-18-legal-engine-design.md). Nothing reads it
yet: the importer (#24) and graph-expanded retrieval (#25) build on this.

Startup must never depend on it. Neo4j is a new service, every merge to main
deploys, and a missing NEO4J_PASSWORD or a slow first boot must not take the
API down with it. So `init()` logs instead of raising, and `health()`
reports the state. Code that needs the graph calls `driver()`, which raises
`LLMUnavailable` (the typed "a dependency is down" error the AI paths
already handle) rather than returning nothing (NFR-01).
"""
from typing import List, Optional

from neo4j import AsyncDriver, AsyncGraphDatabase, NotificationDisabledClassification

from app.config import settings
from app.exceptions import LLMUnavailable
from app.logger import logger

# Unique keys of the design's node labels. IF NOT EXISTS keeps init idempotent
# across restarts and across the web and worker processes racing at boot.
CONSTRAINTS: List[str] = [
    "CREATE CONSTRAINT jurisdiction_code IF NOT EXISTS FOR (j:Jurisdiction) REQUIRE j.code IS UNIQUE",
    "CREATE CONSTRAINT law_id IF NOT EXISTS FOR (l:Law) REQUIRE l.law_id IS UNIQUE",
    "CREATE CONSTRAINT article_id IF NOT EXISTS FOR (a:Article) REQUIRE a.article_id IS UNIQUE",
    "CREATE CONSTRAINT topic_key IF NOT EXISTS FOR (t:Topic) REQUIRE t.key IS UNIQUE",
    "CREATE CONSTRAINT domain_slug IF NOT EXISTS FOR (d:Domain) REQUIRE d.slug IS UNIQUE",
]


class LawGraph:
    _driver: Optional[AsyncDriver] = None
    _ready: bool = False  # connected and schema applied
    _error: Optional[str] = None

    @classmethod
    def configured(cls) -> bool:
        return bool(settings.NEO4J_URI and settings.NEO4J_PASSWORD)

    @classmethod
    def _build_driver(cls) -> AsyncDriver:
        return AsyncGraphDatabase.driver(
            settings.NEO4J_URI,
            auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD),
            connection_timeout=settings.NEO4J_TIMEOUT,
            # "Relationship type REPEALED_BY does not exist" until a repeal is
            # imported: expected for a young library, not worth a log line per query.
            notifications_disabled_classifications=[NotificationDisabledClassification.UNRECOGNIZED],
        )

    @classmethod
    async def init(cls) -> bool:
        """Connect and apply the constraints. Returns whether the graph is
        ready; never raises (see module docstring)."""
        if not cls.configured():
            cls._error = "NEO4J_PASSWORD is not set"
            logger.warning("[law-graph] not configured (NEO4J_PASSWORD unset): law graph disabled")
            return False
        try:
            if cls._driver is None:
                cls._driver = cls._build_driver()
            await cls._driver.verify_connectivity()
            for statement in CONSTRAINTS:
                await cls._driver.execute_query(statement, database_=settings.NEO4J_DATABASE)
        except Exception as e:
            cls._ready = False
            cls._error = type(e).__name__
            # The exception text can carry the URI; the type is enough to act on.
            logger.warning("[law-graph] unreachable at startup (%s): law graph disabled until it answers", cls._error)
            return False
        cls._ready, cls._error = True, None
        logger.info("[law-graph] connected, %d constraints ensured", len(CONSTRAINTS))
        return True

    @classmethod
    async def driver(cls) -> AsyncDriver:
        """The driver for graph queries. Retries init once if startup missed
        the graph (e.g. Neo4j booted after the API), else raises."""
        if not cls._ready and not await cls.init():
            raise LLMUnavailable(f"The law graph (Neo4j) is unavailable: {cls._error}")
        assert cls._driver is not None
        return cls._driver

    @classmethod
    async def health(cls) -> dict:
        """Reachability for /health: never the URI's credentials or the password."""
        if not cls.configured():
            return {"configured": False, "reachable": False, "error": "NEO4J_PASSWORD is not set"}
        try:
            if cls._driver is None:
                cls._driver = cls._build_driver()
            await cls._driver.verify_connectivity()
        except Exception as e:
            return {"configured": True, "reachable": False, "error": type(e).__name__}
        if not cls._ready:
            await cls.init()
        return {"configured": True, "reachable": True, "schema_ready": cls._ready}

    @classmethod
    async def close(cls) -> None:
        if cls._driver is not None:
            await cls._driver.close()
        cls._driver, cls._ready = None, False

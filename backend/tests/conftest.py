"""
Shared test setup.

- Settings are loaded from the repo's .env.example (never the real .env) so
  tests are hermetic and CI needs no secrets.
- Unit tests (tests/unit) need nothing running.
- Integration tests (tests/integration) need a MongoDB at TEST_MONGO_URI
  (`make test` starts a disposable one; CI uses a service container). Each
  test gets its own throwaway database.
- Nothing here talks to an LLM, Qdrant, MinIO or NATS — code that depends on
  a model is out of scope for automated tests (see AGENTS.md).
"""
import os
import uuid
from pathlib import Path

import pytest

_ENV_EXAMPLE = Path(__file__).resolve().parents[2] / ".env.example"


def _load_env_example() -> None:
    for raw in _ENV_EXAMPLE.read_text().splitlines():
        line = raw.split(" #", 1)[0].strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


_load_env_example()
TEST_MONGO_URI = os.environ.get("TEST_MONGO_URI", "mongodb://localhost:27018")
os.environ["MONGO_URI"] = TEST_MONGO_URI


@pytest.fixture(autouse=True)
def no_fact_extraction_llm(monkeypatch):
    """The compliance job reads contract facts with an agent (#4). A test
    that doesn't stub it must never reach a model: fail it fast, the way an
    unreachable model would."""
    from app.exceptions import LLMUnavailable
    from app.services import jobs

    def _unreachable(clauses, names, *args, **kwargs):
        raise LLMUnavailable("no LLM in tests")

    monkeypatch.setattr(jobs, "extract_facts", _unreachable)

    # And the law router (#49), stubbed at its model boundary as a model
    # that names no domain: the deterministic routing still runs, so the
    # per-domain law check (#50) has a plan. Tests of a router failure stub
    # it themselves.
    from app.services import law_coordinator

    monkeypatch.setattr(law_coordinator, "classify", lambda clauses, reg: ([], "test-router"))

    # The law review summary (#51): unreachable, as a down model would be;
    # the report must stand without it.
    def _no_summary(report):
        raise LLMUnavailable("no LLM in tests")

    monkeypatch.setattr(jobs, "summarize_law_report", _no_summary)

    # Same for the legal reasoning and checklist agents (#10).
    from app.services import legal_reasoning

    def _no_model(*args, **kwargs):
        raise LLMUnavailable("no LLM in tests")

    monkeypatch.setattr(legal_reasoning, "_reason_batch", _no_model)
    monkeypatch.setattr(legal_reasoning, "_check_window", _no_model)


@pytest.fixture
async def db():
    """Fresh Beanie-initialized database per test, dropped afterwards."""
    from beanie import init_beanie

    from pymongo import AsyncMongoClient
    from pymongo.errors import PyMongoError

    from app.models.activity import ActivityLog
    from app.models.lawyer_handoff import LawyerHandoff
    from app.models.approval import Approval
    from app.models.comment import Comment
    from app.models.contract_analysis import ContractAnalysis
    from app.models.review_round import ReviewRound
    from app.models.owner_feedback import FindingDecision, OwnerRequirement
    from app.models.settings import OrgSettings, UserSettings
    from app.models.contract_version import ContractVersion
    from app.models.documentUploaded import ContractDocument
    from app.models.integrations import Integration, IntegrationSyncLog
    from app.models.job import ProcessingJob
    from app.models.notification import Notification, NotificationPreferences
    from app.models.organization import Invite, Membership, Organization
    from app.models.policy import Template
    from app.models.presence import ContractPresence
    from app.models.project import Project
    from app.models.legal_case import LegalCase
    from app.models.user import User
    from app.models.vault import VaultDocument

    client = AsyncMongoClient(TEST_MONGO_URI, serverSelectionTimeoutMS=2000)
    try:
        await client.admin.command("ping")
    except PyMongoError:
        await client.close()
        if os.environ.get("REQUIRE_INTEGRATION") == "1":
            raise
        pytest.skip(f"MongoDB not reachable at {TEST_MONGO_URI} (run `make test`)")

    name = f"derham_test_{uuid.uuid4().hex[:8]}"
    await init_beanie(
        database=client[name],
        document_models=[
            Notification, NotificationPreferences, Template, ContractDocument, User,
            ProcessingJob, Organization, Membership, Invite, ActivityLog, ContractVersion, ContractAnalysis, ReviewRound, FindingDecision, OwnerRequirement, OrgSettings, UserSettings,
            Comment, Approval, ContractPresence, Integration, IntegrationSyncLog, Project, LegalCase, LawyerHandoff,
            VaultDocument,
        ],
    )
    yield client[name]
    await client.drop_database(name)
    await client.close()


@pytest.fixture
async def api(db):
    """HTTP client against the real FastAPI app (lifespan skipped: no Qdrant/MinIO/NATS)."""
    from httpx import ASGITransport, AsyncClient

    from app.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


@pytest.fixture
async def make_client(db):
    """Factory for extra, independently-authenticated clients (one per user)."""
    from httpx import ASGITransport, AsyncClient

    from app.main import app

    clients: list[AsyncClient] = []

    def _make() -> AsyncClient:
        c = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        clients.append(c)
        return c

    yield _make
    for c in clients:
        await c.aclose()


async def register(client, email: str | None = None, password: str = "password123", name: str = "Test User") -> dict:
    email = email or f"user-{uuid.uuid4().hex[:8]}@example.com"
    res = await client.post("/auth/register", json={"email": email, "password": password, "full_name": name})
    assert res.status_code == 200, res.text
    return res.json()

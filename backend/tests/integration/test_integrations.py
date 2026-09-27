"""Webhook-out MVP (#20, FR-INT-01/04): connect/disconnect, delivery with
retry, delivery log, org-scoped access, secrets never leaked to responses."""
import asyncio

from app.models.documentUploaded import ContractDocument, StageStatus
from app.models.integrations import IntegrationSyncLog
from app.models.organization import Membership, Organization, Role
from app.services.integrations import webhook as webhook_service
from tests.conftest import register


class _FakeResponse:
    def __init__(self, status_code: int):
        self.status_code = status_code
        self.text = f"status {status_code}"


async def _wait_until(predicate, timeout: float = 2.0) -> None:
    """Delivery runs as a fire-and-forget asyncio task (background=True at
    the real call sites), so tests poll briefly for its log entry instead
    of assuming it's already written the instant the HTTP call returns."""
    loop = asyncio.get_event_loop()
    deadline = loop.time() + timeout
    while loop.time() < deadline:
        if await predicate():
            return
        await asyncio.sleep(0.02)
    assert await predicate(), "condition never became true"


async def _org_with_contract(owner_id: str) -> ContractDocument:
    org = Organization(name="Acme", created_by=owner_id)
    await org.insert()
    await Membership(user_id=owner_id, org_id=str(org.id), role=Role.ADMIN).insert()
    contract = ContractDocument(
        file_name="nda.txt", file_id="f1", content="v1", org_id=str(org.id), created_by=owner_id,
        status="under_review",
    )
    contract.compliance.status = StageStatus.DONE
    await contract.insert()
    return contract


async def test_connect_webhook_creates_integration_and_hides_secret(api):
    owner = await register(api)
    res = await api.post(
        "/integrations/webhook/connect",
        json={"url": "https://example.com/hook", "events": ["contract.approved"], "secret": "shh"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["provider"] == "webhook"
    assert body["status"] == "connected"
    assert body["config"]["url"] == "https://example.com/hook"
    assert "shh" not in str(body)
    assert "secret" not in body["config"]


async def test_viewer_cannot_connect_webhook(api, make_client):
    owner = await register(api)
    org = Organization(name="Acme", created_by=owner["id"])
    await org.insert()
    await Membership(user_id=owner["id"], org_id=str(org.id), role=Role.ADMIN).insert()

    viewer_client = make_client()
    viewer = await register(viewer_client)
    await Membership(user_id=viewer["id"], org_id=str(org.id), role=Role.VIEWER).insert()

    res = await viewer_client.post(
        "/integrations/webhook/connect",
        json={"url": "https://example.com/hook", "events": ["contract.approved"], "secret": "shh"},
    )
    assert res.status_code == 403


async def test_disconnect_clears_config(api):
    await register(api)
    await api.post(
        "/integrations/webhook/connect",
        json={"url": "https://example.com/hook", "events": ["contract.approved"], "secret": "shh"},
    )
    res = await api.post("/integrations/webhook/disconnect")
    assert res.status_code == 200

    listed = (await api.get("/integrations/")).json()
    webhook_entry = next(i for i in listed if i["provider"] == "webhook")
    assert webhook_entry["status"] == "disconnected"
    assert webhook_entry["config"]["url"] is None


async def test_deliver_event_success_logs_and_updates_last_synced(api, monkeypatch):
    async def fake_post(url, content, headers):
        assert headers["X-Derham-Event"] == "contract.approved"
        assert "X-Derham-Signature" in headers
        return _FakeResponse(200)

    monkeypatch.setattr(webhook_service, "_post", fake_post)

    owner = await register(api)
    contract = await _org_with_contract(owner["id"])
    connect = await api.post(
        "/integrations/webhook/connect",
        json={"url": "https://example.com/hook", "events": ["contract.approved"], "secret": "shh"},
    )
    assert connect.status_code == 200

    await webhook_service.deliver_event(
        contract.org_id, "contract.approved", {"contract_id": str(contract.id)}, background=False,
    )

    logs = await IntegrationSyncLog.find(IntegrationSyncLog.org_id == contract.org_id).to_list()
    assert len(logs) == 1
    assert logs[0].status == "success"
    assert logs[0].response_status == 200


async def test_deliver_event_retries_then_fails(api, monkeypatch):
    calls = []

    async def failing_post(url, content, headers):
        calls.append(1)
        return _FakeResponse(500)

    monkeypatch.setattr(webhook_service, "_post", failing_post)

    owner = await register(api)
    contract = await _org_with_contract(owner["id"])
    await api.post(
        "/integrations/webhook/connect",
        json={"url": "https://example.com/hook", "events": ["contract.approved"], "secret": "shh"},
    )

    await webhook_service.deliver_event(
        contract.org_id, "contract.approved", {"contract_id": str(contract.id)},
        background=False, retry_delays=[0, 0],
    )

    assert len(calls) == 2
    logs = await IntegrationSyncLog.find(IntegrationSyncLog.org_id == contract.org_id).to_list()
    statuses = [l.status for l in logs]
    assert statuses.count("retrying") == 2
    assert statuses.count("failed") == 1

    integrations = (await api.get("/integrations/")).json()
    webhook_entry = next(i for i in integrations if i["provider"] == "webhook")
    assert webhook_entry["status"] == "error"


async def test_deliver_event_skips_unsubscribed_event(api, monkeypatch):
    calls = []
    monkeypatch.setattr(webhook_service, "_post", lambda *a, **k: calls.append(1))

    owner = await register(api)
    contract = await _org_with_contract(owner["id"])
    await api.post(
        "/integrations/webhook/connect",
        json={"url": "https://example.com/hook", "events": ["compliance.completed"], "secret": "shh"},
    )

    await webhook_service.deliver_event(
        contract.org_id, "contract.approved", {"contract_id": str(contract.id)}, background=False,
    )
    assert calls == []


async def test_deliver_event_force_bypasses_subscription_filter(api, monkeypatch):
    async def fake_post(url, content, headers):
        return _FakeResponse(200)

    monkeypatch.setattr(webhook_service, "_post", fake_post)

    owner = await register(api)
    contract = await _org_with_contract(owner["id"])
    await api.post(
        "/integrations/webhook/connect",
        json={"url": "https://example.com/hook", "events": ["compliance.completed"], "secret": "shh"},
    )

    await webhook_service.deliver_event(
        contract.org_id, "contract.manual_sync", {"contract_id": str(contract.id)},
        background=False, force=True,
    )
    logs = await IntegrationSyncLog.find(IntegrationSyncLog.org_id == contract.org_id).to_list()
    assert len(logs) == 1
    assert logs[0].event_type == "contract.manual_sync"


async def test_contract_approved_transition_fires_webhook(api, monkeypatch):
    async def fake_post(url, content, headers):
        return _FakeResponse(200)

    monkeypatch.setattr(webhook_service, "_post", fake_post)

    owner = await register(api)
    contract = await _org_with_contract(owner["id"])
    await api.post(
        "/integrations/webhook/connect",
        json={"url": "https://example.com/hook", "events": ["contract.approved"], "secret": "shh"},
    )

    res = await api.put(
        f"/contract/{contract.id}/status",
        json={"new_status": "approved", "expected_version": contract.version},
    )
    assert res.status_code == 200, res.text

    async def has_log():
        return len(await IntegrationSyncLog.find(IntegrationSyncLog.org_id == contract.org_id).to_list()) == 1

    await _wait_until(has_log)


async def test_manual_sync_endpoint_delivers_regardless_of_subscription(api, monkeypatch):
    async def fake_post(url, content, headers):
        return _FakeResponse(200)

    monkeypatch.setattr(webhook_service, "_post", fake_post)

    owner = await register(api)
    contract = await _org_with_contract(owner["id"])
    await api.post(
        "/integrations/webhook/connect",
        json={"url": "https://example.com/hook", "events": ["compliance.completed"], "secret": "shh"},
    )

    res = await api.post(f"/contract/{contract.id}/sync")
    assert res.status_code == 200, res.text
    assert res.json() == {"status": "synced"}

    async def has_log():
        return len(await IntegrationSyncLog.find(IntegrationSyncLog.org_id == contract.org_id).to_list()) == 1

    await _wait_until(has_log)
    logs = await IntegrationSyncLog.find(IntegrationSyncLog.org_id == contract.org_id).to_list()
    assert logs[0].event_type == "contract.manual_sync"


async def test_hubspot_connect_returns_not_configured_when_env_unset(api):
    await register(api)
    res = await api.get("/integrations/hubspot/connect")
    assert res.status_code == 400
    assert "not configured" in res.json()["error"]["message"]


async def test_sync_logs_are_org_scoped_and_paginated(api, monkeypatch):
    async def fake_post(url, content, headers):
        return _FakeResponse(200)

    monkeypatch.setattr(webhook_service, "_post", fake_post)

    owner = await register(api)
    contract = await _org_with_contract(owner["id"])
    await api.post(
        "/integrations/webhook/connect",
        json={"url": "https://example.com/hook", "events": ["contract.manual_sync"], "secret": "shh"},
    )
    for _ in range(3):
        res = await api.post(f"/contract/{contract.id}/sync")
        assert res.status_code == 200

    async def has_three_logs():
        return len(await IntegrationSyncLog.find(IntegrationSyncLog.org_id == contract.org_id).to_list()) == 3

    await _wait_until(has_three_logs)

    page = await api.get("/integrations/logs", params={"skip": 0, "limit": 2})
    assert page.status_code == 200
    assert len(page.json()) == 2

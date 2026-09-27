import asyncio
import hashlib
import hmac
import json
from datetime import datetime, timezone
from typing import Any, Optional

import httpx

from app.models.integrations import (
    Integration,
    IntegrationProvider,
    IntegrationStatus,
    IntegrationSyncLog,
    SyncStatus,
)
from app.services.integrations.crypto import decrypt, encrypt

WEBHOOK_TIMEOUT_SECONDS = 10
# Short in-process backoff, not a durable queue — this is the webhook-out
# MVP (#20's suggested breakdown, step 1). A dead endpoint fails within
# ~40s of the triggering request, logged the whole way, rather than being
# silently dropped or blocking that request.
RETRY_DELAYS_SECONDS = [0, 2, 8, 30]


async def connect_webhook(
    org_id: str, url: str, events: list[str], secret: str, connected_by: str
) -> Integration:
    config = {"url": url, "events": events, "secret_encrypted": encrypt(secret)}
    existing = await Integration.find_one(
        Integration.org_id == org_id, Integration.provider == IntegrationProvider.WEBHOOK
    )
    if existing:
        existing.config = config
        existing.status = IntegrationStatus.CONNECTED
        existing.connected_by = connected_by
        existing.error = None
        existing.updated_at = datetime.now(timezone.utc)
        await existing.save()
        return existing

    integration = Integration(
        org_id=org_id,
        provider=IntegrationProvider.WEBHOOK,
        status=IntegrationStatus.CONNECTED,
        config=config,
        connected_by=connected_by,
    )
    await integration.insert()
    return integration


async def disconnect(org_id: str, provider: IntegrationProvider) -> None:
    integration = await Integration.find_one(
        Integration.org_id == org_id, Integration.provider == provider
    )
    if not integration:
        return
    integration.status = IntegrationStatus.DISCONNECTED
    integration.config = {}
    integration.updated_at = datetime.now(timezone.utc)
    await integration.save()


def sign_payload(secret: str, body: bytes) -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


async def _post(url: str, content: bytes, headers: dict[str, str]) -> httpx.Response:
    """Isolated so tests can monkeypatch just the network call — same
    "stub at the boundary" pattern used for LLM agents elsewhere in this
    codebase, applied to an external HTTP call instead."""
    async with httpx.AsyncClient(timeout=WEBHOOK_TIMEOUT_SECONDS) as client:
        return await client.post(url, content=content, headers=headers)


async def _log(
    org_id: str,
    event_type: str,
    contract_id: Optional[str],
    status: SyncStatus,
    attempt: int,
    response_status: Optional[int] = None,
    error: Optional[str] = None,
) -> None:
    await IntegrationSyncLog(
        org_id=org_id,
        provider=IntegrationProvider.WEBHOOK,
        event_type=event_type,
        contract_id=contract_id,
        status=status,
        attempt=attempt,
        response_status=response_status,
        error=error,
    ).insert()


async def _deliver_with_retry(
    integration: Integration,
    event_type: str,
    payload: dict[str, Any],
    retry_delays: list[int],
) -> None:
    url = integration.config["url"]
    secret = decrypt(integration.config["secret_encrypted"])
    body = json.dumps({"event": event_type, "data": payload}).encode()
    signature = sign_payload(secret, body)
    headers = {
        "Content-Type": "application/json",
        "X-Derham-Signature": signature,
        "X-Derham-Event": event_type,
    }
    contract_id = payload.get("contract_id")

    last_error: Optional[str] = None
    for attempt, delay in enumerate(retry_delays, start=1):
        if delay:
            await asyncio.sleep(delay)
        try:
            response = await _post(url, body, headers)
        except httpx.HTTPError as e:
            last_error = str(e)
            await _log(integration.org_id, event_type, contract_id, SyncStatus.RETRYING, attempt, error=last_error)
            continue

        if 200 <= response.status_code < 300:
            await _log(
                integration.org_id, event_type, contract_id, SyncStatus.SUCCESS, attempt,
                response_status=response.status_code,
            )
            integration.last_synced_at = datetime.now(timezone.utc)
            integration.status = IntegrationStatus.CONNECTED
            integration.error = None
            await integration.save()
            return

        last_error = f"HTTP {response.status_code}"
        await _log(
            integration.org_id, event_type, contract_id, SyncStatus.RETRYING, attempt,
            response_status=response.status_code, error=last_error,
        )

    await _log(integration.org_id, event_type, contract_id, SyncStatus.FAILED, len(retry_delays), error=last_error)
    integration.status = IntegrationStatus.ERROR
    integration.error = last_error
    await integration.save()


async def deliver_event(
    org_id: str,
    event_type: str,
    payload: dict[str, Any],
    *,
    background: bool = True,
    retry_delays: Optional[list[int]] = None,
    force: bool = False,
) -> None:
    """FR-INT-01: delivers `event_type` to the org's connected webhook, if
    any, and if it's subscribed to that event. `force=True` (manual "Sync
    now") skips the subscription check — a user who explicitly asked for a
    sync shouldn't be silently ignored just because they never ticked this
    event's checkbox. Fire-and-forget by default (`background=True`) so the
    caller's request never blocks on an external endpoint's latency or
    downtime; tests pass `background=False` to await deterministically."""
    integration = await Integration.find_one(
        Integration.org_id == org_id,
        Integration.provider == IntegrationProvider.WEBHOOK,
        Integration.status != IntegrationStatus.DISCONNECTED,
    )
    if not integration:
        return
    if not force and event_type not in integration.config.get("events", []):
        return

    coro = _deliver_with_retry(integration, event_type, payload, retry_delays or RETRY_DELAYS_SECONDS)
    if background:
        asyncio.create_task(coro)
    else:
        await coro

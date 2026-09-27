from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlencode

import httpx

from app.config import settings
from app.exceptions import BadRequest
from app.models.documentUploaded import ContractDocument
from app.models.integrations import (
    Integration,
    IntegrationProvider,
    IntegrationStatus,
    IntegrationSyncLog,
    SyncStatus,
)
from app.services.integrations.crypto import decrypt, encrypt

AUTHORIZE_URL = "https://app.hubspot.com/oauth/authorize"
TOKEN_URL = "https://api.hubapi.com/oauth/v1/token"
DEALS_URL = "https://api.hubapi.com/crm/v3/objects/deals"
SCOPES = "crm.objects.deals.write crm.objects.deals.read"


def _require_configured() -> None:
    if not settings.HUBSPOT_CLIENT_ID or not settings.HUBSPOT_CLIENT_SECRET:
        raise BadRequest(
            "HubSpot integration is not configured on this server "
            "(missing HUBSPOT_CLIENT_ID/HUBSPOT_CLIENT_SECRET) — this is not "
            "a connection failure, nobody has set up a HubSpot OAuth app yet."
        )


def get_authorize_url(org_id: str) -> str:
    """FR-INT-02. `state` carries the org id — HubSpot's redirect back to
    /integrations/hubspot/callback has no session context of its own to
    identify which org is connecting."""
    _require_configured()
    params = {
        "client_id": settings.HUBSPOT_CLIENT_ID,
        "redirect_uri": settings.HUBSPOT_REDIRECT_URI,
        "scope": SCOPES,
        "state": org_id,
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


async def _post_form(url: str, data: dict[str, str]) -> httpx.Response:
    async with httpx.AsyncClient(timeout=15) as client:
        return await client.post(url, data=data)


async def exchange_code_for_token(org_id: str, code: str, connected_by: str) -> Integration:
    _require_configured()
    response = await _post_form(
        TOKEN_URL,
        {
            "grant_type": "authorization_code",
            "client_id": settings.HUBSPOT_CLIENT_ID,
            "client_secret": settings.HUBSPOT_CLIENT_SECRET,
            "redirect_uri": settings.HUBSPOT_REDIRECT_URI,
            "code": code,
        },
    )
    if response.status_code != 200:
        raise BadRequest(f"HubSpot token exchange failed: {response.text}")
    tokens = response.json()

    config = {
        "access_token_encrypted": encrypt(tokens["access_token"]),
        "refresh_token_encrypted": encrypt(tokens["refresh_token"]),
    }
    existing = await Integration.find_one(
        Integration.org_id == org_id, Integration.provider == IntegrationProvider.HUBSPOT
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
        provider=IntegrationProvider.HUBSPOT,
        status=IntegrationStatus.CONNECTED,
        config=config,
        connected_by=connected_by,
    )
    await integration.insert()
    return integration


async def disconnect(org_id: str) -> None:
    integration = await Integration.find_one(
        Integration.org_id == org_id, Integration.provider == IntegrationProvider.HUBSPOT
    )
    if not integration:
        return
    integration.status = IntegrationStatus.DISCONNECTED
    integration.config = {}
    integration.updated_at = datetime.now(timezone.utc)
    await integration.save()


async def _post_deal(access_token: str, properties: dict[str, str]) -> httpx.Response:
    async with httpx.AsyncClient(timeout=15) as client:
        return await client.post(
            DEALS_URL,
            headers={"Authorization": f"Bearer {access_token}"},
            json={"properties": properties},
        )


async def push_contract(org_id: str, contract: ContractDocument) -> Optional[IntegrationSyncLog]:
    """FR-INT-02: upserts a HubSpot deal for this contract on approval or
    manual sync. Only ever runs once an org has actually completed the
    OAuth flow above — a no-op otherwise, never a faked "synced" state.

    Uses only HubSpot's standard `dealname`/`dealstage` deal properties
    (no custom properties), since those exist on every portal without
    the admin having to pre-create a custom field first."""
    integration = await Integration.find_one(
        Integration.org_id == org_id,
        Integration.provider == IntegrationProvider.HUBSPOT,
        Integration.status == IntegrationStatus.CONNECTED,
    )
    if not integration:
        return None

    access_token = decrypt(integration.config["access_token_encrypted"])
    properties = {
        "dealname": contract.file_name,
        "dealstage": "closedwon" if contract.status.value == "signed" else "presentationscheduled",
    }
    response = await _post_deal(access_token, properties)
    success = 200 <= response.status_code < 300

    log = IntegrationSyncLog(
        org_id=org_id,
        provider=IntegrationProvider.HUBSPOT,
        event_type="contract.manual_sync",
        contract_id=str(contract.id),
        status=SyncStatus.SUCCESS if success else SyncStatus.FAILED,
        response_status=response.status_code,
        error=None if success else response.text,
    )
    await log.insert()

    integration.last_synced_at = datetime.now(timezone.utc)
    integration.status = IntegrationStatus.CONNECTED if success else IntegrationStatus.ERROR
    integration.error = None if success else response.text
    await integration.save()
    return log

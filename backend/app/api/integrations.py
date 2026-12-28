from beanie import PydanticObjectId
from fastapi import APIRouter, Body, Depends, HTTPException, Query

from app.api.vault import pdf_response, vault_response
from app.deps.deps import get_current_user
from app.models.integrations import Integration, IntegrationProvider, IntegrationSyncLog
from app.models.organization import Role
from app.models.user import User
from app.models.vault import VaultDocument
from app.services import vault
from app.services.integrations import api_key, hubspot, webhook
from app.services.organizations import get_or_create_personal_org, get_user_role_in_org

router = APIRouter(prefix="/integrations", tags=["Integrations"])


async def _require_admin(user: User) -> str:
    org = await get_or_create_personal_org(str(user.id), user.full_name)
    role = await get_user_role_in_org(str(user.id), str(org.id))
    if role != Role.ADMIN:
        raise HTTPException(status_code=403, detail="Requires admin role")
    return str(org.id)


def _integration_response(integration: Integration) -> dict:
    """Never includes `config` verbatim (FR-INT-04: secrets never reach
    the frontend) — only the non-secret shape a provider's card needs."""
    safe_config: dict = {}
    if integration.provider == IntegrationProvider.WEBHOOK:
        safe_config = {
            "url": integration.config.get("url"),
            "events": integration.config.get("events", []),
        }
    elif integration.provider == IntegrationProvider.API:
        safe_config = {"hint": integration.config.get("hint")}
    return {
        "provider": integration.provider.value,
        "status": integration.status.value,
        "config": safe_config,
        "last_synced_at": integration.last_synced_at.isoformat() if integration.last_synced_at else None,
        "error": integration.error,
    }


@router.get("/")
async def list_integrations(user: User = Depends(get_current_user)):
    org = await get_or_create_personal_org(str(user.id), user.full_name)
    integrations = await Integration.find(Integration.org_id == str(org.id)).to_list()
    return [_integration_response(i) for i in integrations]


@router.get("/logs")
async def list_sync_logs(
    skip: int = Query(0), limit: int = Query(50), user: User = Depends(get_current_user)
):
    org = await get_or_create_personal_org(str(user.id), user.full_name)
    logs = (
        await IntegrationSyncLog.find(IntegrationSyncLog.org_id == str(org.id))
        .sort("-created_at")
        .skip(skip)
        .limit(limit)
        .to_list()
    )
    return [
        {
            "id": str(entry.id),
            "provider": entry.provider.value,
            "event_type": entry.event_type,
            "contract_id": entry.contract_id,
            "status": entry.status.value,
            "attempt": entry.attempt,
            "response_status": entry.response_status,
            "error": entry.error,
            "created_at": entry.created_at.isoformat(),
        }
        for entry in logs
    ]


@router.post("/webhook/connect")
async def connect_webhook_endpoint(
    url: str = Body(...),
    events: list[str] = Body(...),
    secret: str = Body(...),
    user: User = Depends(get_current_user),
):
    org_id = await _require_admin(user)
    integration = await webhook.connect_webhook(org_id, url, events, secret, str(user.id))
    return _integration_response(integration)


@router.post("/webhook/disconnect")
async def disconnect_webhook_endpoint(user: User = Depends(get_current_user)):
    org_id = await _require_admin(user)
    await webhook.disconnect(org_id, IntegrationProvider.WEBHOOK)
    return {"status": "disconnected"}


@router.post("/api/connect")
async def create_api_key_endpoint(user: User = Depends(get_current_user)):
    """The only response that ever contains the key itself."""
    org_id = await _require_admin(user)
    integration, key = await api_key.create_key(org_id, str(user.id))
    return {**_integration_response(integration), "api_key": key}


@router.post("/api/disconnect")
async def revoke_api_key_endpoint(user: User = Depends(get_current_user)):
    org_id = await _require_admin(user)
    await webhook.disconnect(org_id, IntegrationProvider.API)
    return {"status": "disconnected"}


# Deposited files hold the partner's customer data: admins only.
@router.get("/api/documents")
async def list_vault_documents(
    skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200), user: User = Depends(get_current_user)
):
    org_id = await _require_admin(user)
    docs = (
        await VaultDocument.find(VaultDocument.org_id == org_id)
        .sort("-created_at").skip(skip).limit(limit).to_list()
    )
    return [vault_response(d) for d in docs]


@router.get("/api/documents/{document_id}/file")
async def get_vault_document_file(document_id: PydanticObjectId, user: User = Depends(get_current_user)):
    org_id = await _require_admin(user)
    return pdf_response(*await vault.read(org_id, document_id))


@router.get("/hubspot/connect")
async def hubspot_connect_endpoint(user: User = Depends(get_current_user)):
    org_id = await _require_admin(user)
    return {"authorize_url": hubspot.get_authorize_url(org_id)}


@router.get("/hubspot/callback")
async def hubspot_callback_endpoint(code: str, state: str, user: User = Depends(get_current_user)):
    # `state` is the org id set by get_authorize_url. The browser completing
    # this redirect still carries the same session cookie, so re-derive the
    # org the same way every other endpoint here does (_require_admin)
    # rather than trusting `state` on its own.
    org_id = await _require_admin(user)
    if org_id != state:
        raise HTTPException(status_code=403, detail="This HubSpot connection doesn't match your organization")
    integration = await hubspot.exchange_code_for_token(org_id, code, str(user.id))
    return _integration_response(integration)


@router.post("/hubspot/disconnect")
async def disconnect_hubspot_endpoint(user: User = Depends(get_current_user)):
    org_id = await _require_admin(user)
    await hubspot.disconnect(org_id)
    return {"status": "disconnected"}

import hashlib
import secrets
from datetime import datetime, timezone

from app.models.integrations import Integration, IntegrationProvider, IntegrationStatus


def _digest(key: str) -> str:
    # The key is 256 random bits, so a plain hash is enough (no slow KDF).
    return hashlib.sha256(key.encode()).hexdigest()


async def create_key(org_id: str, connected_by: str) -> tuple[Integration, str]:
    """One key per org; creating a new one revokes the previous one. Only
    its hash is stored, so the returned key can never be shown again."""
    key = f"drh_{secrets.token_urlsafe(32)}"
    integration = await Integration.find_one(
        Integration.org_id == org_id, Integration.provider == IntegrationProvider.API
    ) or Integration(org_id=org_id, provider=IntegrationProvider.API)
    integration.config = {"key_sha256": _digest(key), "hint": key[-4:]}
    integration.status = IntegrationStatus.CONNECTED
    integration.connected_by = connected_by
    integration.updated_at = datetime.now(timezone.utc)
    await integration.save()
    return integration, key


async def find_by_key(key: str) -> Integration | None:
    return await Integration.find_one(
        Integration.provider == IntegrationProvider.API,
        Integration.status == IntegrationStatus.CONNECTED,
        {"config.key_sha256": _digest(key)},
    )

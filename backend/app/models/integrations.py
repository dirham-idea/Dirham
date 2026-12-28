from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from beanie import Document
from pydantic import Field


class IntegrationProvider(str, Enum):
    WEBHOOK = "webhook"
    HUBSPOT = "hubspot"
    API = "api"  # inbound: another application calls us with a key


class IntegrationStatus(str, Enum):
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    ERROR = "error"


class Integration(Document):
    """One connected integration per org per provider (FR-INT-01..04).
    Secrets inside `config` (webhook signing secret, HubSpot OAuth tokens)
    are Fernet-encrypted at rest — see services/integrations/crypto.py —
    and this document is never returned to the frontend as-is; API
    responses always go through a redacting serializer
    (api/integrations.py's _integration_response)."""

    org_id: str
    provider: IntegrationProvider
    status: IntegrationStatus = IntegrationStatus.DISCONNECTED
    config: dict[str, Any] = Field(default_factory=dict)
    connected_by: Optional[str] = None
    last_synced_at: Optional[datetime] = None
    error: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "integrations"


class SyncStatus(str, Enum):
    SUCCESS = "success"
    RETRYING = "retrying"
    FAILED = "failed"


class IntegrationSyncLog(Document):
    """One row per delivery attempt (FR-INT-01's "delivery log"). Never
    stores the payload or any secret — only enough to show what happened
    and let an admin decide whether to retry manually."""

    org_id: str
    provider: IntegrationProvider
    event_type: str
    contract_id: Optional[str] = None
    status: SyncStatus
    attempt: int = 1
    response_status: Optional[int] = None
    error: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "integration_sync_logs"

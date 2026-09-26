from datetime import datetime, timezone

from beanie import Document
from pydantic import Field


class ContractPresence(Document):
    """
    One row per (contract, user) — "this user's edit tab was open as of
    last_seen". Refreshed by a heartbeat while the tab stays focused; a
    row older than PRESENCE_TTL_SECONDS (see services/presence.py) is
    treated as stale rather than actively cleaned up, since presence is
    inherently a snapshot-in-time signal, not a record worth keeping.
    """

    contract_id: str
    user_id: str
    last_seen: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "contract_presence"

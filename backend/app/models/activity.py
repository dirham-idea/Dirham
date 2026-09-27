import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from beanie import Document
from pydantic import Field

GENESIS_HASH = "0"

# User-facing wording for what this chain actually guarantees. Shown by
# GET /activity/verify (never just left in a code comment) so nothing here
# is ever mistaken for a "blockchain verified" claim (PRD N-4) — kept as a
# single constant so #49's Audit Trail page can reuse the exact wording.
CHAIN_GUARANTEE = (
    "Tamper-evident within this database only: editing or deleting an entry "
    "directly in the database breaks the chain and is detected here. This is "
    "not anchored outside this database, so it cannot prove anything to a "
    "party who has full database access."
)


class ActivityLog(Document):
    """
    Tamper-evident activity feed. Every entry stores the hash of the
    previous entry in the same org's chain (like a hash-chained ledger),
    so directly editing or deleting a row in the DB — bypassing the app —
    breaks the chain and is detectable via verify_org_chain(). This is
    internal tamper-evidence only: it proves nothing to a party outside
    this database, since whoever controls the DB could recompute the
    whole chain after tampering.
    """

    org_id: str
    actor_id: str
    action_type: str
    target_type: str
    target_id: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    prev_hash: str
    hash: str

    class Settings:
        name = "activity_log"


def compute_hash(
    prev_hash: str,
    org_id: str,
    actor_id: str,
    action_type: str,
    target_type: str,
    target_id: str,
    metadata: dict[str, Any],
    created_at: datetime,
) -> str:
    """
    Fields are serialized with sort_keys and a fixed separator so the same
    logical entry always hashes the same way regardless of dict ordering.

    created_at is formatted as naive-UTC millisecond precision because
    Mongo/BSON stores datetimes as UTC without tzinfo — a value we hash
    right after constructing it (tz-aware) has to render identically to
    the same value read back from the DB (naive) for verification to
    ever match what was written.
    """
    if created_at.tzinfo is None:
        naive_utc = created_at
    else:
        naive_utc = created_at.astimezone(timezone.utc).replace(tzinfo=None)
    payload = {
        "prev_hash": prev_hash,
        "org_id": org_id,
        "actor_id": actor_id,
        "action_type": action_type,
        "target_type": target_type,
        "target_id": target_id,
        "metadata": metadata,
        "created_at": naive_utc.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3],
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()

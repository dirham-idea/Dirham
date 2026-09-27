from datetime import datetime, timezone
from typing import Any, Optional

from app.models.activity import CHAIN_GUARANTEE, GENESIS_HASH, ActivityLog, compute_hash


async def log_activity(
    org_id: str,
    actor_id: str,
    action_type: str,
    target_type: str,
    target_id: str,
    metadata: Optional[dict[str, Any]] = None,
) -> ActivityLog:
    """
    Appends one entry to the org's hash chain. The chain is scoped per
    org_id (each org gets its own independent chain) so unrelated orgs'
    activity never contends on the same "last entry" lookup.

    Not transactional: two concurrent writes to the same org could both
    read the same prev_hash and race. Acceptable for this feature's
    threat model (detecting direct DB tampering, not concurrent-write
    ordering) — a real fix would need a Mongo transaction or a per-org
    lock, which this app's replica-set-less Mongo doesn't cheaply support.
    """
    metadata = metadata or {}
    last_entry = await ActivityLog.find(ActivityLog.org_id == org_id).sort(
        "-created_at"
    ).limit(1).to_list()
    prev_hash = last_entry[0].hash if last_entry else GENESIS_HASH

    # Mongo/BSON only stores millisecond precision, so a hash computed from
    # the full microsecond-precision timestamp would never match once the
    # entry is read back — round down before hashing so what's hashed is
    # exactly what gets persisted.
    now = datetime.now(timezone.utc)
    created_at = now.replace(microsecond=(now.microsecond // 1000) * 1000)
    entry_hash = compute_hash(
        prev_hash, org_id, actor_id, action_type, target_type, target_id, metadata, created_at
    )

    entry = ActivityLog(
        org_id=org_id,
        actor_id=actor_id,
        action_type=action_type,
        target_type=target_type,
        target_id=target_id,
        metadata=metadata,
        created_at=created_at,
        prev_hash=prev_hash,
        hash=entry_hash,
    )
    await entry.insert()
    return entry


async def get_activity_feed(org_id: str, skip: int = 0, limit: int = 50) -> list[ActivityLog]:
    return await ActivityLog.find(ActivityLog.org_id == org_id).sort(
        "-created_at"
    ).skip(skip).limit(limit).to_list()


async def get_contract_activity_feed(
    contract_id: str, skip: int = 0, limit: int = 50
) -> list[ActivityLog]:
    """
    Per-contract timeline: every entry whose target is this contract —
    both direct contract.* events (target_type="contract") and events on
    things that belong to it, like comment.created, which also targets
    the contract itself rather than the comment.
    """
    return await ActivityLog.find(
        ActivityLog.target_type == "contract", ActivityLog.target_id == contract_id
    ).sort("-created_at").skip(skip).limit(limit).to_list()


async def verify_org_chain(org_id: str) -> dict:
    """
    Walks the org's chain in insertion order, recomputing each entry's
    hash from its stored fields, and confirms it both matches the stored
    hash and links to the previous entry's hash. Returns the id of the
    first broken entry, or None if the whole chain is intact.
    """
    entries = await ActivityLog.find(ActivityLog.org_id == org_id).sort("created_at").to_list()

    expected_prev = GENESIS_HASH
    for entry in entries:
        recomputed = compute_hash(
            entry.prev_hash,
            entry.org_id,
            entry.actor_id,
            entry.action_type,
            entry.target_type,
            entry.target_id,
            entry.metadata,
            entry.created_at,
        )
        if entry.prev_hash != expected_prev or entry.hash != recomputed:
            return {
                "valid": False,
                "broken_at": str(entry.id),
                "checked": len(entries),
                "guarantee": CHAIN_GUARANTEE,
            }
        expected_prev = entry.hash

    return {
        "valid": True,
        "broken_at": None,
        "checked": len(entries),
        "guarantee": CHAIN_GUARANTEE,
    }

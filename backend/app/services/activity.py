from datetime import datetime, timezone
from typing import Any, Optional

from app.models.activity import CHAIN_GUARANTEE, GENESIS_HASH, ActivityLog, compute_hash

PURGE_ACTION_TYPE = "audit.purged"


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


async def get_activity_feed(
    org_id: str,
    skip: int = 0,
    limit: int = 50,
    actor_id: Optional[str] = None,
    action_type: Optional[str] = None,
    target_type: Optional[str] = None,
    target_id: Optional[str] = None,
    from_date: Optional[datetime] = None,
    to_date: Optional[datetime] = None,
) -> tuple[list[ActivityLog], int]:
    """FR-AUD-03: the org-wide audit feed, filterable and paginated. Returns
    (page, total) so the frontend can render page controls without a
    separate count request."""
    conditions = [ActivityLog.org_id == org_id]
    if actor_id:
        conditions.append(ActivityLog.actor_id == actor_id)
    if action_type:
        conditions.append(ActivityLog.action_type == action_type)
    if target_type:
        conditions.append(ActivityLog.target_type == target_type)
    if target_id:
        conditions.append(ActivityLog.target_id == target_id)
    if from_date:
        conditions.append(ActivityLog.created_at >= from_date)
    if to_date:
        conditions.append(ActivityLog.created_at <= to_date)

    query = ActivityLog.find(*conditions)
    total = await query.count()
    entries = await query.sort("-created_at").skip(skip).limit(limit).to_list()
    return entries, total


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


async def purge_org_activity(org_id: str, actor_id: str, before: datetime) -> int:
    """FR-AUD-03 (via #21's OrgSettings.retention_days): deletes entries
    older than `before`, after writing an audit.purged event so the purge
    itself is on the record — never silent (issue #49's "purge is itself
    audited").

    Deleting the oldest entries orphans the first surviving entry's
    prev_hash (it pointed at something now gone). That single dangling
    link per purge is expected, not tampering — recorded in the purge
    event's own metadata so verify_org_chain can tell the two apart."""
    old_entries = await ActivityLog.find(
        ActivityLog.org_id == org_id, ActivityLog.created_at < before
    ).to_list()
    if not old_entries:
        return 0

    first_survivor = await ActivityLog.find(
        ActivityLog.org_id == org_id, ActivityLog.created_at >= before
    ).sort("created_at").limit(1).first_or_none()
    orphaned_prev_hash = first_survivor.prev_hash if first_survivor else None

    count = len(old_entries)
    await log_activity(
        org_id=org_id,
        actor_id=actor_id,
        action_type=PURGE_ACTION_TYPE,
        target_type="organization",
        target_id=org_id,
        metadata={
            "purged_count": count,
            "before": before.isoformat(),
            "orphaned_prev_hash": orphaned_prev_hash,
        },
    )
    await ActivityLog.find(
        ActivityLog.org_id == org_id, ActivityLog.created_at < before
    ).delete()
    return count


async def verify_org_chain(org_id: str) -> dict:
    """
    Walks the org's chain in insertion order, recomputing each entry's
    hash from its stored fields, and confirms it both matches the stored
    hash and links to the previous entry's hash. Returns the id of the
    first broken entry, or None if the whole chain is intact.

    A hash mismatch is always tampering. A prev_hash mismatch is only
    tampering if it isn't one of the org's own recorded purge boundaries
    (see purge_org_activity) — an audited purge is expected to leave
    exactly one such gap per purge, not a broken chain.
    """
    entries = await ActivityLog.find(ActivityLog.org_id == org_id).sort("created_at").to_list()

    forgiven_prev_hashes = {
        entry.metadata.get("orphaned_prev_hash")
        for entry in entries
        if entry.action_type == PURGE_ACTION_TYPE and entry.metadata.get("orphaned_prev_hash")
    }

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
        if entry.hash != recomputed:
            return {
                "valid": False,
                "broken_at": str(entry.id),
                "checked": len(entries),
                "guarantee": CHAIN_GUARANTEE,
            }
        if entry.prev_hash != expected_prev:
            if entry.prev_hash in forgiven_prev_hashes:
                expected_prev = entry.hash
                continue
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

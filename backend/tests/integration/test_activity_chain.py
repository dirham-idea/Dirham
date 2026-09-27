import asyncio
from datetime import datetime, timedelta, timezone

from app.models.activity import CHAIN_GUARANTEE, ActivityLog
from app.services.activity import get_activity_feed, log_activity, purge_org_activity, verify_org_chain


async def _seed(org_id: str, n: int = 3) -> list[ActivityLog]:
    return [
        await log_activity(org_id, "user1", "contract.updated", "contract", f"c{i}", {"i": i})
        for i in range(n)
    ]


async def test_untampered_chain_verifies(db):
    await _seed("org-a")
    result = await verify_org_chain("org-a")
    assert result == {
        "valid": True,
        "broken_at": None,
        "checked": 3,
        "guarantee": CHAIN_GUARANTEE,
    }


async def test_entries_link_to_previous_hash(db):
    entries = await _seed("org-a")
    assert entries[1].prev_hash == entries[0].hash
    assert entries[2].prev_hash == entries[1].hash


async def test_tampered_entry_is_detected(db):
    entries = await _seed("org-a")
    tampered = entries[1]
    await tampered.set({"metadata": {"i": 999}})
    result = await verify_org_chain("org-a")
    assert result["valid"] is False
    assert result["broken_at"] == str(tampered.id)
    assert result["guarantee"] == CHAIN_GUARANTEE


async def test_chains_are_isolated_per_org(db):
    await _seed("org-a", 2)
    await _seed("org-b", 1)
    assert (await verify_org_chain("org-a"))["checked"] == 2
    assert (await verify_org_chain("org-b"))["checked"] == 1


async def test_get_activity_feed_filters_by_action_type(db):
    await log_activity("org-a", "user1", "contract.created", "contract", "c1")
    await log_activity("org-a", "user1", "contract.updated", "contract", "c1")

    entries, total = await get_activity_feed("org-a", action_type="contract.updated")
    assert total == 1
    assert entries[0].action_type == "contract.updated"


async def test_get_activity_feed_filters_by_date_range(db):
    await _seed("org-a", 3)
    far_future = datetime.now(timezone.utc) + timedelta(days=365)

    entries, total = await get_activity_feed("org-a", from_date=far_future)
    assert total == 0
    assert entries == []


async def test_purge_deletes_old_entries_and_audits_itself(db):
    old_entries = await _seed("org-a", 2)
    # log_activity rounds created_at to millisecond precision — without a
    # gap, `cutoff` can tie with the last "old" entry's timestamp, and
    # `created_at < cutoff` would then (correctly) exclude it, flaking
    # this test's exact count.
    await asyncio.sleep(0.01)
    cutoff = datetime.now(timezone.utc)
    await _seed("org-a", 1)  # survives the purge

    purged_count = await purge_org_activity("org-a", "admin-1", cutoff)
    assert purged_count == 2

    remaining_ids = {str(e.id) for e in await ActivityLog.find(ActivityLog.org_id == "org-a").to_list()}
    assert all(str(e.id) not in remaining_ids for e in old_entries)

    purge_events = await ActivityLog.find(
        ActivityLog.org_id == "org-a", ActivityLog.action_type == "audit.purged"
    ).to_list()
    assert len(purge_events) == 1
    assert purge_events[0].metadata["purged_count"] == 2


async def test_verify_tolerates_an_audited_purge_but_not_real_tampering(db):
    await _seed("org-a", 2)
    await asyncio.sleep(0.01)  # see the comment in the purge test above
    cutoff = datetime.now(timezone.utc)
    survivor = (await _seed("org-a", 1))[0]

    await purge_org_activity("org-a", "admin-1", cutoff)
    assert (await verify_org_chain("org-a"))["valid"] is True

    # A real tamper on the surviving entry must still be caught.
    await survivor.set({"metadata": {"tampered": True}})
    result = await verify_org_chain("org-a")
    assert result["valid"] is False
    assert result["broken_at"] == str(survivor.id)

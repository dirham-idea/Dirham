from app.models.activity import CHAIN_GUARANTEE, ActivityLog
from app.services.activity import log_activity, verify_org_chain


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

from datetime import datetime, timedelta, timezone

from app.models.presence import ContractPresence

# How long since the last heartbeat before a viewer is considered gone
# (tab closed, navigated away, laptop went to sleep). Comfortably longer
# than the frontend's heartbeat interval so a couple of missed beats
# don't flicker the indicator on and off.
PRESENCE_TTL_SECONDS = 20


async def heartbeat(contract_id: str, user_id: str) -> None:
    record = await ContractPresence.find_one(
        ContractPresence.contract_id == contract_id, ContractPresence.user_id == user_id
    )
    now = datetime.now(timezone.utc)
    if record:
        record.last_seen = now
        await record.save()
    else:
        await ContractPresence(contract_id=contract_id, user_id=user_id, last_seen=now).insert()


async def get_active_viewers(contract_id: str, exclude_user_id: str) -> list[str]:
    """Returns user_ids of everyone (other than exclude_user_id) whose
    edit tab on this contract has heartbeated within the TTL window."""
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=PRESENCE_TTL_SECONDS)
    records = await ContractPresence.find(
        ContractPresence.contract_id == contract_id, ContractPresence.last_seen >= cutoff
    ).to_list()
    return [r.user_id for r in records if r.user_id != exclude_user_id]

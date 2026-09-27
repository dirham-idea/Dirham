from datetime import datetime, timezone

from app.models.activity import GENESIS_HASH, compute_hash

TS = datetime(2026, 1, 1, tzinfo=timezone.utc)
ARGS = (GENESIS_HASH, "org1", "user1", "contract.updated", "contract", "c1", {"fields": ["content"]}, TS)


def test_hash_is_deterministic():
    assert compute_hash(*ARGS) == compute_hash(*ARGS)


def test_hash_is_sha256_hex():
    h = compute_hash(*ARGS)
    assert len(h) == 64 and int(h, 16) >= 0


def test_any_field_change_changes_hash():
    base = compute_hash(*ARGS)
    for i, replacement in enumerate(["x", "org2", "user2", "contract.deleted", "policy", "c2", {"fields": []}]):
        mutated = list(ARGS)
        mutated[i] = replacement
        assert compute_hash(*mutated) != base, f"field {i} not covered by the hash"


def test_chain_links_on_prev_hash():
    first = compute_hash(*ARGS)
    second = compute_hash(first, *ARGS[1:])
    assert second != first

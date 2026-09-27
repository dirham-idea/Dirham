"""Cross-replica broadcast envelope (#86): NATS core delivers a publish back
to every subscriber on the subject, including the publishing connection
itself if it's also subscribed — the origin-tagging in
services/collab_broadcast.py is the only thing that keeps a replica from
re-applying (and re-publishing) its own edits forever. Pure logic, no I/O."""
from app.services.collab_broadcast import (
    _ORIGIN_ID,
    awareness_subject,
    envelope,
    unwrap,
    updates_subject,
)

_OTHER_REPLICA_ORIGIN = bytes((b + 1) % 256 for b in _ORIGIN_ID)  # any 16 bytes != our own


def test_unwrap_returns_the_payload_for_a_genuinely_remote_message():
    # A real other replica's origin id is never this process's own — build
    # that directly, since envelope() always tags with *our* origin.
    message = _OTHER_REPLICA_ORIGIN + b"a remote replica's update"
    assert unwrap(message) == b"a remote replica's update"


def test_unwrap_drops_our_own_echoed_publish():
    # What envelope() produces is exactly what this process would publish
    # to NATS — a message tagged with its own origin id is what NATS
    # handing our own publish back to us looks like.
    message = envelope(b"our own update, echoed back by the broker")
    assert unwrap(message) is None


def test_unwrap_rejects_a_message_too_short_to_carry_an_origin():
    assert unwrap(b"short") is None


def test_subjects_are_scoped_per_contract_and_never_collide():
    assert updates_subject("c1") != updates_subject("c2")
    assert updates_subject("c1") != awareness_subject("c1")

"""Cross-replica broadcast for the collaborative-editing room server (#86).

`docker-compose.prod.yml` runs the backend with `--workers 2` (and any real
deployment may run more than one replica). #85's room state — the in-memory
`Y.Doc` and the set of connected WebSocket clients per contract
(`services/collab.py`) — lives inside one process. Two collaborators whose
connections land on different processes would never see each other's edits
or cursors without this: every room's document updates and awareness
(cursor/selection) changes are relayed over NATS core pub/sub (fan-out, not
a durable queue — `services.jetstream.get_nats_connection()`, no new infra)
to every other replica's room for the same contract, and every replica
applies what it receives to its own room, which then reaches that replica's
own locally-connected clients through the room's already-existing internals.

Loop safety: NATS core delivers a publish back to every subscriber on the
subject, including the publishing connection itself if it's also
subscribed — so every outbound message is tagged with this process's random
origin id, and an inbound message carrying our own origin id is dropped
unread (`_unwrap`). A message that reached us from a genuinely different
replica is applied via `Doc.apply_update`/`Awareness.apply_awareness_update`
directly; CRDT updates are idempotent, so nothing further is needed for a
duplicate that slips through some other way to be safe.
"""
from __future__ import annotations

import asyncio
import contextlib
import uuid
from typing import Any, Awaitable, Callable, Protocol

from pycrdt import create_awareness_message
from pycrdt.websocket.yroom import YRoom

from app.services.jetstream import get_nats_connection

UPDATES_SUBJECT_PREFIX = "collab.updates."
AWARENESS_SUBJECT_PREFIX = "collab.awareness."

# Unique per process, generated once at import time — this is what lets a
# replica recognize (and drop) its own publish echoed back by NATS.
_ORIGIN_ID = uuid.uuid4().bytes  # 16 bytes

# Passed as the `origin` to Awareness.apply_awareness_update() for a change
# that arrived from another replica, so the awareness observer below can
# tell "just applied a remote update" apart from every other origin
# (a locally connected client, or a genuine local state set) and skip
# re-publishing it — the other half of loop safety, for awareness.
_REMOTE_ORIGIN = object()


def updates_subject(contract_id: str) -> str:
    return f"{UPDATES_SUBJECT_PREFIX}{contract_id}"


def awareness_subject(contract_id: str) -> str:
    return f"{AWARENESS_SUBJECT_PREFIX}{contract_id}"


def envelope(payload: bytes) -> bytes:
    return _ORIGIN_ID + payload


def unwrap(message: bytes) -> bytes | None:
    """None if `message` is this same process's own publish, echoed back by
    NATS; otherwise the payload with the origin prefix stripped."""
    if len(message) < 16:
        return None
    origin, payload = message[:16], message[16:]
    if origin == _ORIGIN_ID:
        return None
    return payload


class Broadcaster(Protocol):
    """The pub/sub primitive RoomBroadcast needs. `NatsBroadcaster` is the
    real implementation; tests use an in-memory fake so the relay logic is
    exercised without a running NATS server (see AGENTS.md — nothing in
    this test suite talks to NATS)."""

    async def publish(self, subject: str, payload: bytes) -> None: ...

    async def subscribe(self, subject: str, callback: Callable[[bytes], Awaitable[None]]) -> None: ...


class NatsBroadcaster:
    async def publish(self, subject: str, payload: bytes) -> None:
        nc = await get_nats_connection()
        await nc.publish(subject, payload)

    async def subscribe(self, subject: str, callback: Callable[[bytes], Awaitable[None]]) -> None:
        nc = await get_nats_connection()

        async def _handler(msg: Any) -> None:
            await callback(msg.data)

        await nc.subscribe(subject, cb=_handler)


class RoomBroadcast:
    """Wires one YRoom's Doc updates and awareness changes to a Broadcaster,
    in both directions. One instance per room, for the room's lifetime —
    rooms are never torn down early (see services/collab.py), so neither is
    this."""

    def __init__(self, contract_id: str, room: YRoom, broadcaster: Broadcaster):
        self._contract_id = contract_id
        self._room = room
        self._broadcaster = broadcaster
        # Guards Doc.apply_update()'s reentrancy: applying a remote update
        # fires every observer on the Doc, including the one below that
        # would otherwise think it's a new local edit and publish it right
        # back out.
        self._applying_remote_update = False

    async def start(self) -> None:
        self._room.ydoc.observe(self._on_local_doc_update)
        self._room.awareness.observe(self._on_local_awareness_change)
        await self._broadcaster.subscribe(
            updates_subject(self._contract_id), self._on_remote_doc_update
        )
        await self._broadcaster.subscribe(
            awareness_subject(self._contract_id), self._on_remote_awareness
        )

    def _on_local_doc_update(self, event: Any) -> None:
        if self._applying_remote_update:
            return
        self._publish_soon(updates_subject(self._contract_id), envelope(event.update))

    async def _on_remote_doc_update(self, message: bytes) -> None:
        payload = unwrap(message)
        if payload is None:
            return
        self._applying_remote_update = True
        try:
            self._room.ydoc.apply_update(payload)
        finally:
            self._applying_remote_update = False

    def _on_local_awareness_change(self, topic: str, changes: tuple[dict, Any]) -> None:
        clients_by_kind, origin = changes
        if topic != "update" or origin is _REMOTE_ORIGIN:
            return
        client_ids = [client_id for group in clients_by_kind.values() for client_id in group]
        if not client_ids:
            return
        state = self._room.awareness.encode_awareness_update(client_ids)
        self._publish_soon(awareness_subject(self._contract_id), envelope(state))

    async def _on_remote_awareness(self, message: bytes) -> None:
        payload = unwrap(message)
        if payload is None:
            return
        self._room.awareness.apply_awareness_update(payload, origin=_REMOTE_ORIGIN)
        # apply_awareness_update() only updates this replica's Awareness
        # state — unlike a client-originated message (handled in
        # YRoom.serve), nothing else relays it to this replica's own
        # connected clients, so that's done explicitly here.
        wire_message = create_awareness_message(payload)
        for client in list(self._room.clients):
            with contextlib.suppress(Exception):
                await client.send(wire_message)

    def _publish_soon(self, subject: str, payload: bytes) -> None:
        asyncio.create_task(self._broadcaster.publish(subject, payload))

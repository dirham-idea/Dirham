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
subscribed — so every outbound message is tagged with a random origin id
(one per RoomBroadcast instance, i.e. effectively one per process, since a
process runs exactly one ContractCollabServer — see get_collab_server's
singleton), and an inbound message carrying that same origin id is dropped
unread (`unwrap`). A message that reached us from a genuinely different
replica is applied via `Doc.apply_update`/`Awareness.apply_awareness_update`
directly; CRDT updates are idempotent, so nothing further is needed for a
duplicate that slips through some other way to be safe.
"""
from __future__ import annotations

import asyncio
import contextlib
import uuid
from typing import Any, Awaitable, Callable, Optional, Protocol

from pycrdt import create_awareness_message
from pycrdt.websocket.yroom import YRoom

from app.services.jetstream import get_nats_connection

UPDATES_SUBJECT_PREFIX = "collab.updates."
AWARENESS_SUBJECT_PREFIX = "collab.awareness."
SYNC_REQUEST_SUBJECT_PREFIX = "collab.sync-request."
SYNC_REPLY_SUBJECT_PREFIX = "collab.sync-reply."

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


def sync_request_subject(contract_id: str) -> str:
    return f"{SYNC_REQUEST_SUBJECT_PREFIX}{contract_id}"


def sync_reply_subject(contract_id: str) -> str:
    return f"{SYNC_REPLY_SUBJECT_PREFIX}{contract_id}"


async def sync_from_peers(
    contract_id: str, broadcaster: Broadcaster, timeout: float = 0.3
) -> Optional[bytes]:
    """Asks whether any other replica already has this contract's room
    live and, if so, returns its current full document state.

    Why this has to happen before a brand-new room seeds from Mongo: two
    replicas that each independently seed a fresh `Doc()` with the same
    Mongo content produce two Y.Docs with UNRELATED CRDT histories (each
    insert has a different client id and clock) — merging them later
    doesn't cleanly converge to "the text," it can interleave or duplicate
    it, because Yjs has no way to know the two independently-typed "start"s
    are supposed to be the same content. Deriving a new room from an
    existing live replica's actual state (via `Doc.apply_update`) instead
    keeps every replica's room on one shared causal history. Returns None
    if nobody answers in time — nobody else has this room open right now,
    or this genuinely is the first time anyone has, in which case the
    caller falls back to seeding from Mongo as before."""
    loop = asyncio.get_event_loop()
    result: asyncio.Future = loop.create_future()

    async def _on_reply(message: bytes) -> None:
        if not result.done():
            result.set_result(message)

    unsubscribe = await broadcaster.subscribe(sync_reply_subject(contract_id), _on_reply)
    try:
        await broadcaster.publish(sync_request_subject(contract_id), b"")
        try:
            return await asyncio.wait_for(result, timeout=timeout)
        except asyncio.TimeoutError:
            return None
    finally:
        await unsubscribe()


def envelope(origin_id: bytes, payload: bytes) -> bytes:
    return origin_id + payload


def unwrap(origin_id: bytes, message: bytes) -> bytes | None:
    """None if `message` carries `origin_id` — this same replica's own
    publish, echoed back by NATS; otherwise the payload with the origin
    prefix stripped."""
    if len(message) < 16:
        return None
    origin, payload = message[:16], message[16:]
    if origin == origin_id:
        return None
    return payload


Unsubscribe = Callable[[], Awaitable[None]]


class Broadcaster(Protocol):
    """The pub/sub primitive RoomBroadcast needs. `NatsBroadcaster` is the
    real implementation; tests use an in-memory fake so the relay logic is
    exercised without a running NATS server (see AGENTS.md — nothing in
    this test suite talks to NATS)."""

    async def publish(self, subject: str, payload: bytes) -> None: ...

    async def subscribe(
        self, subject: str, callback: Callable[[bytes], Awaitable[None]]
    ) -> Unsubscribe: ...


class NatsBroadcaster:
    async def publish(self, subject: str, payload: bytes) -> None:
        nc = await get_nats_connection()
        await nc.publish(subject, payload)

    async def subscribe(
        self, subject: str, callback: Callable[[bytes], Awaitable[None]]
    ) -> Unsubscribe:
        nc = await get_nats_connection()

        async def _handler(msg: Any) -> None:
            await callback(msg.data)

        sub = await nc.subscribe(subject, cb=_handler)
        return sub.unsubscribe


class NullBroadcaster:
    """No cross-replica relay at all — publish is a no-op, and nothing
    subscribed here is ever called (so `sync_from_peers` always times out
    to its Mongo-seed fallback, never hangs waiting on a reply that can't
    come). This is the explicit way to run a single, non-replicated
    instance without a reachable NATS — e.g. tests (see AGENTS.md: nothing
    in this suite talks to NATS) — as opposed to NatsBroadcaster silently
    failing to connect."""

    async def publish(self, subject: str, payload: bytes) -> None:
        return None

    async def subscribe(
        self, subject: str, callback: Callable[[bytes], Awaitable[None]]
    ) -> Unsubscribe:
        async def _unsubscribe() -> None:
            return None

        return _unsubscribe


class RoomBroadcast:
    """Wires one YRoom's Doc updates and awareness changes to a Broadcaster,
    in both directions. One instance per room, for as long as that room
    object exists. `ContractCollabServer` (services/collab.py) creates one
    on every new room and stops it when `auto_clean_rooms` deletes that room
    (last client disconnects) — a room reopened later gets a brand-new Doc
    and a brand-new RoomBroadcast, so a stale one must not keep relaying
    into an abandoned Doc or leak its NATS subscriptions."""

    def __init__(
        self,
        contract_id: str,
        room: YRoom,
        broadcaster: Broadcaster,
        origin_id: Optional[bytes] = None,
    ):
        self._contract_id = contract_id
        self._room = room
        self._broadcaster = broadcaster
        # One id per instance — in production that's one per process (see
        # the module docstring), and in tests it's what lets two
        # RoomBroadcasts in the same test process behave like two separate
        # replicas instead of forever seeing every message as their own.
        self._origin_id = origin_id if origin_id is not None else uuid.uuid4().bytes
        self._doc_subscription: Any = None
        self._awareness_subscription: Optional[str] = None
        self._unsubscribe_updates: Optional[Unsubscribe] = None
        self._unsubscribe_awareness: Optional[Unsubscribe] = None
        self._unsubscribe_sync: Optional[Unsubscribe] = None
        # Guards Doc.apply_update()'s reentrancy: applying a remote update
        # fires every observer on the Doc, including the one below that
        # would otherwise think it's a new local edit and publish it right
        # back out.
        self._applying_remote_update = False

    async def start(self) -> None:
        self._doc_subscription = self._room.ydoc.observe(self._on_local_doc_update)
        self._awareness_subscription = self._room.awareness.observe(
            self._on_local_awareness_change
        )
        self._unsubscribe_updates = await self._broadcaster.subscribe(
            updates_subject(self._contract_id), self._on_remote_doc_update
        )
        self._unsubscribe_awareness = await self._broadcaster.subscribe(
            awareness_subject(self._contract_id), self._on_remote_awareness
        )
        # Answers another replica's sync_from_peers() request with this
        # room's current full state, so a room created there afterward
        # shares this room's causal history instead of an unrelated one
        # independently re-seeded from Mongo (see sync_from_peers).
        self._unsubscribe_sync = await self._broadcaster.subscribe(
            sync_request_subject(self._contract_id), self._on_sync_request
        )

    async def stop(self) -> None:
        if self._doc_subscription is not None:
            self._room.ydoc.unobserve(self._doc_subscription)
        if self._awareness_subscription is not None:
            self._room.awareness.unobserve(self._awareness_subscription)
        if self._unsubscribe_updates is not None:
            await self._unsubscribe_updates()
        if self._unsubscribe_sync is not None:
            await self._unsubscribe_sync()
        if self._unsubscribe_awareness is not None:
            await self._unsubscribe_awareness()

    async def _on_sync_request(self, _message: bytes) -> None:
        await self._broadcaster.publish(
            sync_reply_subject(self._contract_id), self._room.ydoc.get_update()
        )

    def _on_local_doc_update(self, event: Any) -> None:
        if self._applying_remote_update:
            return
        self._publish_soon(
            updates_subject(self._contract_id), envelope(self._origin_id, event.update)
        )

    async def _on_remote_doc_update(self, message: bytes) -> None:
        payload = unwrap(self._origin_id, message)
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
        self._publish_soon(
            awareness_subject(self._contract_id), envelope(self._origin_id, state)
        )

    async def _on_remote_awareness(self, message: bytes) -> None:
        payload = unwrap(self._origin_id, message)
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

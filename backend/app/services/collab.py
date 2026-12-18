"""FR-COL-08..10 (#85): the real-time collaborative editor's CRDT room
server. One `YRoom` per contract, each backed by its own SQLite update log
so a backend restart doesn't silently lose edits made since the last
checkpoint save (#47's `ContractVersion` snapshot). Every room is also wired
to the shared NATS broadcast backplane (`services/collab_broadcast.py`, #86)
so `docker-compose.prod.yml`'s multi-worker deployment converges instead of
silently forking per process.
"""
from pathlib import Path
from typing import Optional

import asyncio
from beanie import PydanticObjectId
from pycrdt import Doc, Text
from pycrdt.store import SQLiteYStore, YDocNotFound
from pycrdt.websocket import WebsocketServer
from pycrdt.websocket.websocket_server import exception_logger
from pycrdt.websocket.yroom import YRoom

from app.config import settings
from app.repositories.contract import ContractRepository
from app.services.collab_broadcast import Broadcaster, NatsBroadcaster, RoomBroadcast, sync_from_peers

STORE_DIR = Path(settings.COLLAB_STORE_DIR)


def normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _store_for(contract_id: str) -> SQLiteYStore:
    """Build the persistence handle for one contract's room.

    pycrdt quirk this exists for: `SQLiteYStore(path)`'s constructor arg is
    ONLY the `path` COLUMN discriminator used in the store's SQL — the
    actual file is `db_path`, which defaults to the CWD-relative literal
    `"ystore.db"`. Without the override below, every room in the process
    shares one file whose location drifts with the working directory (and
    whose rows are keyed by junk tmpdir-dependent path strings), so a
    restart "loses" history that was never in a stable file to begin with.
    """
    STORE_DIR.mkdir(parents=True, exist_ok=True)
    store = SQLiteYStore(contract_id)
    store.db_path = str(STORE_DIR / f"{contract_id}.db")
    return store


async def _replay_history(contract_id: str, ydoc: Doc) -> bool:
    """Applies any previously-persisted updates for this contract's room
    onto a fresh Doc. Returns True if there was history to replay — used
    to decide whether this is a brand-new room that still needs seeding
    from the contract's current Mongo content."""
    store = _store_for(contract_id)
    found = False
    async with store:
        try:
            async for update, *_rest in store.read():
                ydoc.apply_update(update)
                found = True
        except YDocNotFound:
            pass
    return found


class ContractCollabServer(WebsocketServer):
    """Overrides room creation to attach per-contract SQLite persistence,
    seed a brand-new room from the contract's current saved content —
    without this, two people opening a contract for the first time would
    start from a blank document instead of what's actually saved — and wire
    the room to the cross-replica broadcast backplane (#86)."""

    def __init__(self, *args, broadcaster: Optional[Broadcaster] = None, **kwargs):
        super().__init__(*args, **kwargs)
        self._broadcaster = broadcaster or NatsBroadcaster()
        self._broadcasts: dict[str, RoomBroadcast] = {}

    async def get_room(self, name: str) -> YRoom:
        if name not in self.rooms:
            ydoc = Doc()
            had_history = await _replay_history(name, ydoc)

            if not had_history:
                # #86: another replica may already have this room live —
                # ask before seeding from Mongo. Two replicas that each
                # independently seed a fresh Doc with the same Mongo
                # content end up with unrelated CRDT histories for it (each
                # insert has a different client id/clock), which doesn't
                # cleanly converge later, it can interleave or duplicate
                # text. Deriving from an existing replica's actual state
                # keeps every replica on one shared history instead.
                peer_state = await sync_from_peers(name, self._broadcaster)
                seeded = False
                if peer_state is not None:
                    ydoc.apply_update(peer_state)
                    seeded = True
                else:
                    contract = await ContractRepository.get_contract_by_id(PydanticObjectId(name))
                    if contract and contract.content:
                        # CodeMirror counts "\r\n" as one character and the
                        # Y.Text as two, so a room seeded with Windows line
                        # endings applies every edit at a shifted position
                        # and garbles the text. Seed it with "\n" only.
                        ydoc.get("content", type=Text).insert(0, normalize_newlines(contract.content))
                        seeded = True
                if seeded:
                    # Persist the seed itself as the log's first update: the
                    # seed goes into a bare Doc with no observer attached, so
                    # without this nothing about it ever reaches the store —
                    # and every later update is causally dependent on it. A
                    # restart replaying only the later updates onto an empty
                    # Doc would integrate nothing (dangling origins) and come
                    # back blank.
                    seed_store = _store_for(name)
                    async with seed_store:
                        await seed_store.write(ydoc.get_update())

            self.rooms[name] = YRoom(
                ready=self.rooms_ready,
                ystore=_store_for(name),
                ydoc=ydoc,
                exception_handler=self.exception_handler,
                log=self.log,
            )
            broadcast = RoomBroadcast(name, self.rooms[name], self._broadcaster)
            await broadcast.start()
            self._broadcasts[name] = broadcast

        room = self.rooms[name]
        await self.start_room(room)
        # Don't hand out the room until it is fully ready to observe,
        # broadcast AND persist: room startup is async, and any update made
        # before the ydoc observer attaches is never seen by anyone (not
        # relayed AND not stored), while updates broadcast before the store
        # finishes starting are relayed to clients but DROPPED by the store
        # (write-before-start raises inside _broadcast_updates, where it's
        # only logged). Either gap silently diverges the live doc from the
        # persisted log — exactly the restart-data-loss this store exists
        # to prevent. `ydoc_observed` is the library's own "observer
        # attached" signal; `db_initialized` is the store's "ready" signal.
        for _ in range(100):
            store_ready = room.ystore.db_initialized if room.ystore else None
            if store_ready is not None and room.ydoc_observed.is_set():
                await store_ready.wait()
                break
            await asyncio.sleep(0.02)
        return room

    async def delete_room(self, *, name: Optional[str] = None, room: Optional[YRoom] = None) -> None:
        """`WebsocketServer.serve()` calls this (via `auto_clean_rooms`)
        once a room's last client disconnects. A room reopened later gets a
        brand-new Doc and a brand-new RoomBroadcast in get_room() above, so
        the old RoomBroadcast must be stopped here — otherwise it keeps
        relaying into an abandoned Doc and leaks its NATS subscriptions,
        one pair per open/close cycle, for as long as the process runs."""
        resolved_name = name if name is not None else self.get_room_name(room)
        broadcast = self._broadcasts.pop(resolved_name, None)
        if broadcast is not None:
            await broadcast.stop()
        await super().delete_room(name=name, room=room)


_collab_server: Optional[ContractCollabServer] = None


def get_collab_server() -> ContractCollabServer:
    global _collab_server
    if _collab_server is None:
        _collab_server = ContractCollabServer(exception_handler=exception_logger)
    return _collab_server


async def start_collab_server() -> None:
    server = get_collab_server()
    await server.start()


async def stop_collab_server() -> None:
    server = get_collab_server()
    if server.running:
        await server.stop()

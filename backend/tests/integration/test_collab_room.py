"""Real-time collaborative editor room server (#85, FR-COL-08..10): seeding
a fresh room from the contract's saved content, persisting live edits so a
backend restart doesn't lose them, and relaying changes to connected
clients. Most tests below exercise the room-management logic directly
against `room.ydoc` via FakeChannel, which is exactly what a real client's
sync messages would mutate.

The two tests at the bottom are different: a real pycrdt client speaking
the actual wire protocol (`create_sync_message`/`handle_sync_message`, the
same primitives `frontend/src/lib/collab-ws.ts` implements in JS) against a
real uvicorn server hosting the actual `collab_endpoint` over a real
TCP/WebSocket connection — not FakeChannel. That's deliberate: it is the
one thing FakeChannel-based tests structurally cannot cover (auth, role
gating and the raw wire format all actually working together end to end,
not just the room-management logic in isolation) — the JS<->Python
interop probe."""
import asyncio
import contextlib
import uuid

import pycrdt
import pytest
import uvicorn
import websockets
from fastapi import FastAPI
from httpx import AsyncClient
from pycrdt import Text
from pycrdt.store import YDocNotFound

from app.api.auth import router as auth_router
from app.api.collab import router as collab_router
from app.models.documentUploaded import ContractDocument
from app.models.organization import Membership, Organization, Role
from app.services.collab import ContractCollabServer, _store_for, get_collab_server
from app.services.collab_broadcast import NullBroadcaster


@pytest.fixture(autouse=True)
def _no_real_nats(monkeypatch):
    """This suite is about single-room management logic, not cross-replica
    broadcast (#86, tests/integration/test_collab_broadcast.py) — and per
    AGENTS.md, nothing here talks to NATS. `ContractCollabServer`'s default
    broadcaster is real NATS, so every construction below (including via
    the module-level get_collab_server() singleton) is redirected to a
    no-op one, and the singleton is reset so each test gets a fresh server
    built against it, not a real-NATS one some earlier test constructed."""
    monkeypatch.setattr("app.services.collab.NatsBroadcaster", NullBroadcaster)
    monkeypatch.setattr("app.services.collab._collab_server", None)


class FakeChannel:
    """A minimal stand-in for a real Yjs client's WebSocket, matching the
    `pycrdt.Channel` protocol `YRoom.serve` expects: async iteration for
    inbound (client -> room) messages, `.send()` for outbound (room ->
    client) ones."""

    def __init__(self, path: str):
        self.path = path
        self._inbound: asyncio.Queue[bytes] = asyncio.Queue()
        self.outbound: asyncio.Queue[bytes] = asyncio.Queue()

    def __aiter__(self):
        return self

    async def __anext__(self) -> bytes:
        return await self._inbound.get()

    async def send(self, message: bytes) -> None:
        self.outbound.put_nowait(message)

    async def recv(self) -> bytes:
        return await self._inbound.get()


async def _make_contract(content: str = "hello world") -> ContractDocument:
    contract = ContractDocument(file_name="nda.txt", file_id="f1", content=content)
    await contract.insert()
    return contract


async def test_fresh_room_seeds_from_contract_content(db, tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.collab.STORE_DIR", tmp_path)
    contract = await _make_contract("Original saved content.")

    server = ContractCollabServer()
    async with server:
        room = await server.get_room(str(contract.id))
        assert str(room.ydoc.get("content", type=Text)) == "Original saved content."


async def test_edits_persist_across_a_server_restart(db, tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.collab.STORE_DIR", tmp_path)
    contract = await _make_contract("v1")

    server = ContractCollabServer()
    async with server:
        room = await server.get_room(str(contract.id))
        room.ydoc.get("content", type=Text).insert(0, "LIVE EDIT: ")

        # The room writes updates to its store on a background task — wait
        # for it rather than assuming it's already flushed. Poll through a
        # fresh, short-lived store handle each lap, NEVER the live room's
        # own store object: abandoning a read mid-transaction on the live
        # object (the `return True` below exits inside the SELECT) poisons
        # its lock and can roll back the very write we're waiting for.
        # Room/store startup is async — the store may not be started yet
        # (RuntimeError), or started but the background persist task hasn't
        # flushed the edit yet (YDocNotFound on empty read). Both just mean
        # "not yet" — keep polling instead of failing on the first lap.
        async def _written():
            store = _store_for(str(contract.id))
            async with store:
                try:
                    found = False
                    async for _ in store.read():
                        found = True
                    return found
                except (RuntimeError, YDocNotFound):
                    return False

        for _ in range(100):
            if await _written():
                break
            await asyncio.sleep(0.02)
        else:
            raise AssertionError("update was never persisted to the store")

    # A brand-new server/room instance, same store directory — simulates a
    # backend restart. It must recover the live edit, not just the
    # original seed content.
    restarted = ContractCollabServer()
    async with restarted:
        room2 = await restarted.get_room(str(contract.id))
        assert str(room2.ydoc.get("content", type=Text)) == "LIVE EDIT: v1"


async def test_out_of_band_change_is_relayed_to_a_connected_client(db, tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.collab.STORE_DIR", tmp_path)
    contract = await _make_contract("start")

    server = ContractCollabServer()
    async with server:
        channel = FakeChannel(str(contract.id))
        serve_task = asyncio.create_task(server.serve(channel))
        try:
            # The room sends an initial SYNC_STEP1 the moment a client
            # connects — drain it before asserting on the next message.
            await asyncio.wait_for(channel.outbound.get(), timeout=2.0)

            room = server.rooms[str(contract.id)]
            room.ydoc.get("content", type=Text).insert(0, "server pushed this: ")

            message = await asyncio.wait_for(channel.outbound.get(), timeout=2.0)
            assert message[0] == 0  # YMessageType.SYNC
        finally:
            serve_task.cancel()
            channel._inbound.put_nowait(b"")  # unblock __anext__ if still waiting


async def _start_real_server() -> tuple[uvicorn.Server, "asyncio.Task[None]", int]:
    """A real uvicorn server on a real (OS-assigned) port, hosting only the
    routes this probe needs — running as a task on THIS event loop rather
    than its own thread/process, so it shares the same Motor/Beanie client
    the `db` fixture set up (a separate thread would get its own event
    loop, and AsyncMongoClient refuses to be used across event loops)."""
    mini_app = FastAPI()
    mini_app.include_router(auth_router)
    mini_app.include_router(collab_router)
    config = uvicorn.Config(mini_app, host="127.0.0.1", port=0, log_level="warning")
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    for _ in range(200):
        if server.started:
            break
        await asyncio.sleep(0.02)
    else:
        raise AssertionError("uvicorn never started")
    port = server.servers[0].sockets[0].getsockname()[1]
    return server, task, port


async def _stop_real_server(server: uvicorn.Server, task: "asyncio.Task[None]") -> None:
    server.should_exit = True
    with contextlib.suppress(Exception):
        await asyncio.wait_for(task, timeout=5)


async def _register_over_http(port: int, full_name: str) -> tuple[dict, str]:
    async with AsyncClient(base_url=f"http://127.0.0.1:{port}") as client:
        res = await client.post(
            "/auth/register",
            json={
                "email": f"{uuid.uuid4().hex[:8]}@example.com",
                "password": "password123",
                "full_name": full_name,
            },
        )
        assert res.status_code == 200, res.text
        token = client.cookies.get("access_token")
        assert token
        return res.json(), token


async def _sync_once(ws, doc: pycrdt.Doc) -> None:
    """One round of the two-way SYNC_STEP1 handshake collab-ws.ts does on
    every (re)connect: send our own state vector, then answer whatever the
    room sends back — its own SYNC_STEP1 (we reply with our SYNC_STEP2,
    which is how OUR updates reach the room) and its SYNC_STEP2 reply to
    ours (which we just apply, no further reply)."""
    await ws.send(pycrdt.create_sync_message(doc))
    for _ in range(2):
        msg = await ws.recv()
        if isinstance(msg, str) or msg[0] != 0:  # skip anything not YMessageType.SYNC
            continue
        reply = pycrdt.handle_sync_message(msg[1:], doc)
        if reply is not None:
            await ws.send(reply)


async def test_real_websocket_client_syncs_and_relays_through_the_real_endpoint(
    db, tmp_path, monkeypatch
):
    """JS<->Python wire interop probe: a real pycrdt client speaking the
    same raw sync-message protocol as the JS client, over a real
    TCP/WebSocket connection to the actual `collab_endpoint` (auth cookie,
    role gate, StarletteChannel and all) — not FakeChannel. Confirms the
    production endpoint really does authenticate, seed from Mongo, and
    relay a live edit to a second, later-connecting client."""
    monkeypatch.setattr("app.services.collab.STORE_DIR", tmp_path)
    server, task, port = await _start_real_server()
    try:
        alice, token_a = await _register_over_http(port, "Alice")
        bob, token_b = await _register_over_http(port, "Bob")

        org = Organization(name="Acme", created_by=alice["id"])
        await org.insert()
        await Membership(user_id=alice["id"], org_id=str(org.id), role=Role.EDITOR).insert()
        await Membership(user_id=bob["id"], org_id=str(org.id), role=Role.EDITOR).insert()
        contract = ContractDocument(
            file_name="nda.txt", file_id="f1", content="start", org_id=str(org.id), created_by=alice["id"]
        )
        await contract.insert()

        path = f"ws://127.0.0.1:{port}/contract/{contract.id}/collab"

        async with get_collab_server():
            doc_a = pycrdt.Doc()
            async with websockets.connect(
                path, additional_headers={"Cookie": f"access_token={token_a}"}
            ) as ws:
                await _sync_once(ws, doc_a)
                # Seeded from the contract's Mongo content, same as the
                # FakeChannel-based seeding tests above — this time through
                # the real endpoint and a real wire-protocol reply.
                assert str(doc_a.get("content", type=Text)) == "start"

                doc_a.get("content", type=Text).insert(0, "LIVE: ")
                await ws.send(pycrdt.create_update_message(doc_a.get_update()))
                await asyncio.sleep(0.1)  # let the room relay/persist before disconnecting

            # A second, different collaborator sees Alice's live edit —
            # proving the room relayed it, not just accepted it.
            doc_b = pycrdt.Doc()
            async with websockets.connect(
                path, additional_headers={"Cookie": f"access_token={token_b}"}
            ) as ws:
                await _sync_once(ws, doc_b)
                assert str(doc_b.get("content", type=Text)) == "LIVE: start"
    finally:
        await _stop_real_server(server, task)


async def test_real_websocket_denies_viewer_role_with_the_documented_close_code(
    db, tmp_path, monkeypatch
):
    """A viewer-only member's connection must be refused with 4403 — and
    delivered as an actual close code a client can branch on (`denied` in
    collab-ws.ts), not silently accepted or dropped as an opaque 1006.
    Regression coverage for a real bug this probe caught: `collab_endpoint`
    used to call `websocket.close(code=...)` BEFORE `.accept()`, which
    never completes the WebSocket handshake — a real client never receives
    that code, only a generic abnormal-closure with none of the 4401/4403/
    4404 detail collab-ws.ts's `onclose` handler depends on."""
    monkeypatch.setattr("app.services.collab.STORE_DIR", tmp_path)
    server, task, port = await _start_real_server()
    try:
        viewer, token = await _register_over_http(port, "Vera")
        org = Organization(name="Acme", created_by=viewer["id"])
        await org.insert()
        await Membership(user_id=viewer["id"], org_id=str(org.id), role=Role.VIEWER).insert()
        contract = ContractDocument(
            file_name="nda.txt", file_id="f1", content="x", org_id=str(org.id), created_by=viewer["id"]
        )
        await contract.insert()

        path = f"ws://127.0.0.1:{port}/contract/{contract.id}/collab"

        async with get_collab_server():
            with pytest.raises(websockets.exceptions.ConnectionClosed) as exc_info:
                async with websockets.connect(
                    path, additional_headers={"Cookie": f"access_token={token}"}
                ) as ws:
                    await ws.recv()
            assert exc_info.value.code == 4403
    finally:
        await _stop_real_server(server, task)


async def test_offline_client_reconnect_merges_without_clobbering(db, tmp_path, monkeypatch):
    """FR-COL-07 boundary (#84/#85): while two editors are live in the same
    room, edits merge automatically. This proves the other half explicitly
    called for in #85 — a client that drops offline, keeps editing locally
    (buffered only in its own Y.Doc, same as CodeMirror would while
    disconnected), then reconnects: its buffered edit must merge into the
    room alongside whatever the other, still-connected editor did meanwhile
    — neither side's edit silently clobbers the other's."""
    monkeypatch.setattr("app.services.collab.STORE_DIR", tmp_path)
    server, task, port = await _start_real_server()
    try:
        alice, token_a = await _register_over_http(port, "Alice")
        bob, token_b = await _register_over_http(port, "Bob")
        org = Organization(name="Acme", created_by=alice["id"])
        await org.insert()
        await Membership(user_id=alice["id"], org_id=str(org.id), role=Role.EDITOR).insert()
        await Membership(user_id=bob["id"], org_id=str(org.id), role=Role.EDITOR).insert()
        contract = ContractDocument(
            file_name="nda.txt", file_id="f1", content="start", org_id=str(org.id), created_by=alice["id"]
        )
        await contract.insert()

        path = f"ws://127.0.0.1:{port}/contract/{contract.id}/collab"

        async with get_collab_server():
            doc_a = pycrdt.Doc()
            async with websockets.connect(
                path, additional_headers={"Cookie": f"access_token={token_a}"}
            ) as ws:
                await _sync_once(ws, doc_a)
                doc_a.get("content", type=Text).insert(0, "A-EDIT ")
                await ws.send(pycrdt.create_update_message(doc_a.get_update()))
                await asyncio.sleep(0.1)
            # Alice "goes offline": her own WebSocket is closed, but her
            # local Y.Doc (like a browser tab that lost connectivity) keeps
            # taking edits nobody else has seen yet.
            doc_a.get("content", type=Text).insert(0, "OFFLINE-EDIT ")

            # Bob, still connected the whole time, makes his own edit.
            doc_b = pycrdt.Doc()
            async with websockets.connect(
                path, additional_headers={"Cookie": f"access_token={token_b}"}
            ) as ws:
                await _sync_once(ws, doc_b)
                assert "A-EDIT" in str(doc_b.get("content", type=Text))
                doc_b.get("content", type=Text).insert(0, "B-EDIT ")
                await ws.send(pycrdt.create_update_message(doc_b.get_update()))
                await asyncio.sleep(0.1)

            # Alice reconnects — her offline edit must merge in alongside
            # Bob's, not overwrite it (and not be dropped).
            async with websockets.connect(
                path, additional_headers={"Cookie": f"access_token={token_a}"}
            ) as ws:
                await _sync_once(ws, doc_a)
                merged = str(doc_a.get("content", type=Text))
                assert "OFFLINE-EDIT" in merged
                assert "B-EDIT" in merged
                assert "A-EDIT" in merged
                assert "start" in merged
    finally:
        await _stop_real_server(server, task)

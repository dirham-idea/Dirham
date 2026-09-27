"""Real-time collaborative editor room server (#85, FR-COL-08..10): seeding
a fresh room from the contract's saved content, persisting live edits so a
backend restart doesn't lose them, and relaying changes to connected
clients. Doesn't simulate a full Yjs wire-protocol client (that's the
frontend's job, and untestable from here) — instead exercises the actual
room-management logic directly against `room.ydoc`, which is exactly what
a real client's sync messages would mutate."""
import asyncio

from pycrdt import Text
from pycrdt.store import YDocNotFound

from app.models.documentUploaded import ContractDocument
from app.services.collab import ContractCollabServer, _store_for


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

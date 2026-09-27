"""Cross-replica room broadcast (#86): docker-compose.prod.yml's --workers 2
means two collaborators on the same contract can land on different backend
processes. These tests simulate exactly that — two separate
ContractCollabServer instances (standing in for two replicas, each with its
own local SQLite store directory, same as two separate containers would
have), wired to the SAME FakeBroadcaster (standing in for the shared NATS
subject both would really be publishing/subscribing to) — and prove a
client connected to one converges with a client connected to the other, for
both document content and awareness (cursor) state. No real NATS involved;
see AGENTS.md — this test suite doesn't talk to NATS, only the pure relay
logic is exercised."""
import asyncio
from contextlib import AsyncExitStack, asynccontextmanager

from pycrdt import Awareness, Text

from app.models.documentUploaded import ContractDocument
from app.services.collab import ContractCollabServer


class FakeChannel:
    """Same minimal `pycrdt.Channel` stand-in test_collab_room.py uses."""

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


class FakeBroadcaster:
    """A shared in-memory stand-in for the NATS subject every real replica
    would publish/subscribe to. Delivers a publish to every subscriber on
    that subject, including one registered by the SAME FakeBroadcaster
    instance that published it — replicating real NATS core's behavior
    (self-delivery) closely enough that the origin-tagging in
    collab_broadcast.py is actually exercised, not bypassed by the fake."""

    def __init__(self):
        self._subscribers: dict[str, list] = {}

    async def publish(self, subject: str, payload: bytes) -> None:
        for callback in list(self._subscribers.get(subject, [])):
            asyncio.create_task(callback(payload))

    async def subscribe(self, subject: str, callback):
        self._subscribers.setdefault(subject, []).append(callback)

        async def _unsubscribe() -> None:
            self._subscribers[subject].remove(callback)

        return _unsubscribe


async def _make_contract(content: str = "start") -> ContractDocument:
    contract = ContractDocument(file_name="nda.txt", file_id="f1", content=content)
    await contract.insert()
    return contract


async def _drain_one(channel: FakeChannel, timeout: float = 2.0) -> bytes:
    return await asyncio.wait_for(channel.outbound.get(), timeout=timeout)


@asynccontextmanager
async def _two_replicas(contract_id: str, tmp_path, monkeypatch):
    """Two live ContractCollabServer instances, each pointed at its own
    store directory (monkeypatched around each one's room creation, so a
    single shared monkeypatch target doesn't make them collide on the same
    SQLite file the way two real, disk-isolated replicas never would),
    sharing one FakeBroadcaster, each already serving one connected client
    for `contract_id`. Yields (replica_a, replica_b, client_a, client_b)."""
    bus = FakeBroadcaster()
    replica_a = ContractCollabServer(broadcaster=bus)
    replica_b = ContractCollabServer(broadcaster=bus)

    async with AsyncExitStack() as stack:
        monkeypatch.setattr("app.services.collab.STORE_DIR", tmp_path / "replica-a")
        await stack.enter_async_context(replica_a)
        client_a = FakeChannel(contract_id)
        task_a = asyncio.create_task(replica_a.serve(client_a))
        stack.callback(task_a.cancel)
        stack.callback(client_a._inbound.put_nowait, b"")
        await _drain_one(client_a)  # room created against replica-a's store

        monkeypatch.setattr("app.services.collab.STORE_DIR", tmp_path / "replica-b")
        await stack.enter_async_context(replica_b)
        client_b = FakeChannel(contract_id)
        task_b = asyncio.create_task(replica_b.serve(client_b))
        stack.callback(task_b.cancel)
        stack.callback(client_b._inbound.put_nowait, b"")
        await _drain_one(client_b)  # room created against replica-b's store

        yield replica_a, replica_b, client_a, client_b


async def test_an_edit_on_one_replica_converges_on_another(db, tmp_path, monkeypatch):
    contract = await _make_contract("start")

    async with _two_replicas(str(contract.id), tmp_path, monkeypatch) as (
        replica_a,
        replica_b,
        _client_a,
        _client_b,
    ):
        room_a = replica_a.rooms[str(contract.id)]
        room_a.ydoc.get("content", type=Text).insert(0, "EDITED ON REPLICA A: ")

        # Replica A's own client sees it locally (already covered by #85's
        # tests) — what matters here is that replica B's room, which never
        # received this edit directly, converges too.
        room_b = replica_b.rooms[str(contract.id)]
        for _ in range(100):
            if str(room_b.ydoc.get("content", type=Text)) == "EDITED ON REPLICA A: start":
                break
            await asyncio.sleep(0.02)
        else:
            raise AssertionError("replica B never converged with replica A's edit")


async def test_awareness_cursor_state_converges_across_replicas(db, tmp_path, monkeypatch):
    contract = await _make_contract("start")

    async with _two_replicas(str(contract.id), tmp_path, monkeypatch) as (
        replica_a,
        replica_b,
        _client_a,
        _client_b,
    ):
        room_a = replica_a.rooms[str(contract.id)]
        room_b = replica_b.rooms[str(contract.id)]

        # A fresh, independent Awareness bound to A's own ydoc, the way a
        # real connecting client's local awareness object would be — not
        # room_a.awareness itself, which is the server's own.
        alice_awareness = Awareness(room_a.ydoc)
        alice_awareness.set_local_state({"name": "Alice", "cursor": 42})
        state = alice_awareness.encode_awareness_update([alice_awareness.client_id])
        room_a.awareness.apply_awareness_update(state, origin="local")

        for _ in range(100):
            if alice_awareness.client_id in room_b.awareness.states:
                break
            await asyncio.sleep(0.02)
        else:
            raise AssertionError("replica B never saw Alice's cursor from replica A")

        assert room_b.awareness.states[alice_awareness.client_id] == {
            "name": "Alice",
            "cursor": 42,
        }

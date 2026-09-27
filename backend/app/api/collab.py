from beanie import PydanticObjectId
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.deps.roles import check_contract_access
from app.models.organization import Role
from app.models.user import User
from app.repositories.contract import ContractRepository
from app.services.auth_service import decode_token
from app.services.collab import get_collab_server

router = APIRouter(tags=["Collaboration"])


class StarletteChannel:
    """Adapts a Starlette `WebSocket` to the `pycrdt.Channel` protocol
    (`.path`, async `send`/`recv`, async iteration) `YRoom`/`WebsocketServer`
    expect — the same role `HttpxWebsocket`/`ASGIWebsocket` play in
    `pycrdt.websocket`, just against the FastAPI-native WebSocket object so
    this endpoint can use this codebase's normal auth/role checks first."""

    def __init__(self, websocket: WebSocket, path: str):
        self._websocket = websocket
        self._path = path

    @property
    def path(self) -> str:
        return self._path

    def __aiter__(self):
        return self

    async def __anext__(self) -> bytes:
        try:
            return await self._websocket.receive_bytes()
        except WebSocketDisconnect:
            raise StopAsyncIteration()

    async def send(self, message: bytes) -> None:
        await self._websocket.send_bytes(message)

    async def recv(self) -> bytes:
        return await self._websocket.receive_bytes()


async def _authenticate(websocket: WebSocket) -> User | None:
    """Same cookie-based session check as `deps.get_current_user`, adapted
    for a WebSocket connection (no `Request`/HTTP response cycle to raise
    an HTTPException into) — cookies are available on the handshake
    before `.accept()`, same as `Request.cookies`."""
    token = websocket.cookies.get("access_token")
    if not token:
        return None
    try:
        user_id = decode_token(token, "access")
    except Exception:
        return None
    return await User.get(user_id)


@router.websocket("/contract/{contract_id}/collab")
async def collab_endpoint(websocket: WebSocket, contract_id: str):
    """FR-COL-08/09: the live collaborative-editing room for one contract's
    content. Every connected client's CRDT updates and awareness (cursor/
    selection) messages are relayed by the room server (services/collab.py)
    to every other connected client — see YRoom.serve for the wire
    protocol, which this endpoint never touches directly.

    `.accept()` runs before any of the auth/role checks below, even though
    none of them need it to run: a WebSocket closed with a code before the
    handshake completes never delivers that code to a real client — the
    browser (and any other well-behaved client) only sees an opaque 1006
    "abnormal closure", never 4401/4403/4404. Accepting first, then closing
    with the specific code, is the only way `collab-ws.ts`'s `onclose`
    handler can actually tell "not logged in" apart from "no permission"
    apart from "contract doesn't exist" and react accordingly (denied vs.
    reconnect-with-backoff).
    """
    await websocket.accept()

    user = await _authenticate(websocket)
    if not user:
        await websocket.close(code=4401)
        return

    try:
        contract_object_id = PydanticObjectId(contract_id)
    except Exception:
        await websocket.close(code=4400)
        return

    contract = await ContractRepository.get_contract_by_id(contract_object_id)
    if not contract:
        await websocket.close(code=4404)
        return

    try:
        await check_contract_access(contract, user, Role.EDITOR)
    except Exception:
        await websocket.close(code=4403)
        return

    channel = StarletteChannel(websocket, contract_id)
    server = get_collab_server()
    try:
        await server.serve(channel)
    except WebSocketDisconnect:
        pass

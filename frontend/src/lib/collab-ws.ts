import * as Y from "yjs";
import * as awarenessProtocol from "y-protocols/awareness";
import * as syncProtocol from "y-protocols/sync";
import * as encoding from "lib0/encoding";
import * as decoding from "lib0/decoding";

// Top-level Yjs wire-protocol envelope types. These live in the `y-websocket`
// package (which we deliberately DON'T use — it appends `/<room>` to the URL,
// but our endpoint is the fixed path `/contract/{id}/collab`). The values are
// protocol constants shared with `pycrdt-websocket`'s room server, stable
// across implementations.
const MESSAGE_SYNC = 0;
const MESSAGE_AWARENESS = 1;

export type CollabStatus =
  | "connecting"
  | "live"
  | "reconnecting"
  | "denied"
  | "closed";

export interface CollabConnection {
  readonly doc: Y.Doc;
  readonly awareness: awarenessProtocol.Awareness;
  connect(): void;
  disconnect(): void;
  onStatus(listener: (status: CollabStatus, code?: number) => void): () => void;
  /** Called each time the server's state has been applied (sync step 2). */
  onSynced(listener: () => void): () => void;
}

interface CollabConnectionOptions {
  /** Base backoff between reconnects; doubles each attempt up to 10s. */
  baseBackoffMs?: number;
}

/**
 * Minimal framework-free Yjs client for one contract's collab room
 * (`GET /contract/{contract_id}/collab`, FR-COL-08/09). Speaks the standard
 * sync + awareness protocol our `pycrdt-websocket` room server implements:
 * SYNC_STEP1 on open, STEP2/UPDATE replies, local-update broadcast, and
 * awareness exchange both ways. Handles reconnect with backoff; the server
 * replays missed updates from the room's Y.Doc on every fresh sync, so a
 * reconnect converges without any client-side catch-up bookkeeping.
 *
 * Auth is the normal session cookie (sent automatically on same-site WS
 * handshakes). A 4401/4403 close means not-logged-in / view-only — surfaced
 * as `denied` with the code so the UI can offer read-only mode instead of
 * spinning on reconnects that will never succeed.
 */
export function createCollabConnection(
  url: string,
  options: CollabConnectionOptions = {}
): CollabConnection {
  const doc = new Y.Doc();
  const awareness = new awarenessProtocol.Awareness(doc);
  // Origin tag so updates applied FROM the wire aren't echoed back to it.
  const remoteOrigin = { from: "collab-server" };

  const listeners = new Set<(status: CollabStatus, code?: number) => void>();
  const syncedListeners = new Set<() => void>();
  let ws: WebSocket | null = null;
  let stopped = false;
  let failures = 0;
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

  const baseBackoffMs = options.baseBackoffMs ?? 500;

  function emit(status: CollabStatus, code?: number) {
    for (const listener of listeners) listener(status, code);
  }

  function sendSyncStep1() {
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    const encoder = encoding.createEncoder();
    encoding.writeVarUint(encoder, MESSAGE_SYNC);
    syncProtocol.writeSyncStep1(encoder, doc);
    ws.send(encoding.toUint8Array(encoder));
  }

  function sendAwarenessState() {
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    const encoder = encoding.createEncoder();
    encoding.writeVarUint(encoder, MESSAGE_AWARENESS);
    encoding.writeVarUint8Array(
      encoder,
      awarenessProtocol.encodeAwarenessUpdate(awareness, [awareness.clientID])
    );
    ws.send(encoding.toUint8Array(encoder));
  }

  function handleMessage(data: ArrayBuffer) {
    const encoder = encoding.createEncoder();
    const decoder = decoding.createDecoder(new Uint8Array(data));
    const messageType = decoding.readVarUint(decoder);
    if (messageType === MESSAGE_SYNC) {
      encoding.writeVarUint(encoder, MESSAGE_SYNC);
      const syncType = syncProtocol.readSyncMessage(decoder, encoder, doc, remoteOrigin);
      if (syncType === syncProtocol.messageYjsSyncStep2) {
        for (const listener of syncedListeners) listener();
      }
      if (encoding.length(encoder) > 1) {
        ws?.readyState === WebSocket.OPEN &&
          ws.send(encoding.toUint8Array(encoder));
      }
    } else if (messageType === MESSAGE_AWARENESS) {
      awarenessProtocol.applyAwarenessUpdate(
        awareness,
        decoding.readVarUint8Array(decoder),
        remoteOrigin
      );
    }
    // MESSAGE_AUTH (2) is never sent by our server — auth failures arrive
    // as WebSocket close codes instead (see onclose below).
  }

  // Local keystrokes → wire.
  const onLocalUpdate = (update: Uint8Array, origin: unknown) => {
    if (origin === remoteOrigin) return;
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    const encoder = encoding.createEncoder();
    encoding.writeVarUint(encoder, MESSAGE_SYNC);
    syncProtocol.writeUpdate(encoder, update);
    ws.send(encoding.toUint8Array(encoder));
  };

  // Local cursor/selection/identity → wire.
  const onLocalAwareness = (
    changes: { added: number[]; updated: number[]; removed: number[] },
    origin: unknown
  ) => {
    if (origin === remoteOrigin) return;
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    const changed = [...changes.added, ...changes.updated, ...changes.removed];
    const encoder = encoding.createEncoder();
    encoding.writeVarUint(encoder, MESSAGE_AWARENESS);
    encoding.writeVarUint8Array(
      encoder,
      awarenessProtocol.encodeAwarenessUpdate(awareness, changed)
    );
    ws.send(encoding.toUint8Array(encoder));
  };

  function scheduleReconnect() {
    if (stopped) return;
    failures += 1;
    const delay = Math.min(baseBackoffMs * 2 ** (failures - 1), 10000);
    emit("reconnecting");
    reconnectTimer = setTimeout(() => {
      reconnectTimer = null;
      open();
    }, delay);
  }

  function open() {
    if (stopped) return;
    emit(failures === 0 ? "connecting" : "reconnecting");
    const socket = new WebSocket(url);
    socket.binaryType = "arraybuffer";
    ws = socket;

    socket.onopen = () => {
      failures = 0;
      emit("live");
      sendSyncStep1();
      sendAwarenessState();
    };

    socket.onmessage = (event) => {
      if (event.data instanceof ArrayBuffer) handleMessage(event.data);
    };

    socket.onclose = (event) => {
      if (ws !== socket) return;
      ws = null;
      if (stopped) {
        emit("closed");
        return;
      }
      // Auth/permission failures will never succeed on retry — surface
      // them distinctly so the UI can fall back to read-only mode.
      if (event.code === 4401 || event.code === 4403 || event.code === 4404) {
        emit("denied", event.code);
        return;
      }
      scheduleReconnect();
    };

    socket.onerror = () => {
      // onclose follows with the detail; nothing to do here.
    };
  }

  return {
    doc,
    awareness,
    connect() {
      stopped = false;
      failures = 0;
      doc.on("update", onLocalUpdate);
      awareness.on("update", onLocalAwareness);
      open();
    },
    disconnect() {
      stopped = true;
      if (reconnectTimer) {
        clearTimeout(reconnectTimer);
        reconnectTimer = null;
      }
      doc.off("update", onLocalUpdate);
      awareness.off("update", onLocalAwareness);
      awareness.destroy();
      if (ws) {
        const socket = ws;
        ws = null;
        try {
          socket.close();
        } catch {
          // Already gone — nothing to close.
        }
      }
      emit("closed");
    },
    onStatus(listener) {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
    onSynced(listener) {
      syncedListeners.add(listener);
      return () => {
        syncedListeners.delete(listener);
      };
    },
  };
}

/**
 * Pair each connected user with a stable, distinct cursor color derived
 * from their user id — same id always maps to the same color, so "the
 * blue cursor" stays meaningful across sessions.
 */
const CURSOR_COLORS = [
  "#b45309",
  "#0d9488",
  "#4f46e5",
  "#be185d",
  "#15803d",
  "#c2410c",
  "#0369a1",
  "#7e22ce",
];

export function cursorColorFor(userId: string): string {
  let hash = 0;
  for (let i = 0; i < userId.length; i++) {
    hash = (hash * 31 + userId.charCodeAt(i)) | 0;
  }
  return CURSOR_COLORS[Math.abs(hash) % CURSOR_COLORS.length];
}

/** Build the room WebSocket URL from the configured API base URL. */
export function collabRoomUrl(apiBaseUrl: string, contractId: string): string {
  const wsBase = apiBaseUrl.replace(/^http/, "ws");
  return `${wsBase}/contract/${contractId}/collab`;
}

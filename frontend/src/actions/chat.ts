import { api } from "./api";

export type ChatEventType = "token" | "tool_call" | "error" | "done";

export interface ChatEvent {
  type: ChatEventType;
  // token
  text?: string;
  // tool_call
  name?: string;
  arguments?: string;
  // error
  message?: string;
  code?: number;
}

export const chatActions = {
  /**
   * Consumes the backend's SSE chat stream (POST /chat/stream), yielding
   * each event as it arrives. Same fetch + manual ReadableStream-reader
   * pattern as jobsActions.streamJob (actions/jobs.ts) — goes through the
   * shared credentials:"include" cookie auth rather than EventSource's
   * separate (POST-incompatible, anyway) handling.
   *
   * One-shot: unlike a background job, there's nothing to reconnect to if
   * the connection drops mid-answer — Hermes isn't persisting this turn
   * anywhere the caller could resume from (by design, see #62's memory
   * isolation decision), so a drop just ends the stream; the caller
   * should surface that as an error the user can retry.
   */
  async *streamChat(message: string, contractId?: string): AsyncGenerator<ChatEvent> {
    const parseEvent = (block: string): ChatEvent | null => {
      const lines = block.split("\n");
      let eventType: string | null = null;
      let dataLine: string | null = null;
      for (const line of lines) {
        if (line.startsWith("event:")) eventType = line.slice(6).trim();
        else if (line.startsWith("data:")) dataLine = line.slice(5).trim();
      }
      if (!eventType || dataLine === null) return null;
      try {
        return { type: eventType as ChatEventType, ...JSON.parse(dataLine) };
      } catch {
        return null;
      }
    };

    const response = await fetch(`${api.baseUrl}/chat/stream`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, contract_id: contractId ?? null }),
    });

    if (!response.ok || !response.body) {
      yield { type: "error", message: `Chat request failed (${response.status})` };
      return;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const events = buffer.split("\n\n");
      buffer = events.pop() ?? "";

      for (const block of events) {
        const event = parseEvent(block);
        if (event) yield event;
      }
    }

    const tail = parseEvent(buffer);
    if (tail) yield tail;
  },
};

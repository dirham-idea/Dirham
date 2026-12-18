import { api } from "./api";

import type { Lawyer } from "./lawyers";

export type ChatEventType = "token" | "tool_call" | "citations" | "lawyers" | "error" | "done";

export type ChatMode = "contracts" | "law";

export interface ChatTurn {
  role: "user" | "assistant";
  content: string;
}

/** A law article the chat's law tools returned (FR-LAW-11). */
export interface ChatLawSource {
  article_id?: string;
  article?: string;
  law_id?: string;
  law_title?: string | null;
  jo_ref?: string | null;
  in_force?: boolean;
  wording_of?: string | null;
  amended_since?: string[];
  text_fr?: string | null;
  text_ar?: string | null;
  source_url_fr?: string | null;
  source_url_ar?: string | null;
  // A Journal Officiel text (search_journal)
  text_id?: string;
  title?: string | null;
  heading?: string | null;
  year?: number | null;
  source_url?: string | null;
  excerpt?: string | null;
}

/** One citation marker of the answer, checked by the backend against what
 * the law tools returned this turn. */
export interface ChatCitation {
  marker: string;
  id: string;
  quote: string | null;
  verified: boolean;
  reason: string | null;
  source: ChatLawSource | null;
}

export interface ChatEvent {
  type: ChatEventType;
  // token
  text?: string;
  // tool_call
  name?: string;
  arguments?: string;
  // citations
  citations?: ChatCitation[];
  // lawyers (the law assistant's suggestions)
  lawyers?: Lawyer[];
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
  async *streamChat(
    message: string,
    options: { contractId?: string; mode?: ChatMode; history?: ChatTurn[] } = {},
  ): AsyncGenerator<ChatEvent> {
    const { contractId, mode = "contracts", history = [] } = options;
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
      body: JSON.stringify({ message, contract_id: contractId ?? null, mode, history }),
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

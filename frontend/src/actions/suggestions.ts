import { api } from "./api";

export interface SuggestionTag {
  name: string;
}

export interface ClauseSuggestion {
  title: string;
  action: string;
  tags: SuggestionTag[];
  body: string;
  relevance_score: number;
}

export interface SuggestionsResponse {
  suggestions: ClauseSuggestion[];
  paragraph?: string;
}

export interface SuggestionsRequest {
  content: string;
  query?: string;
}

export type SuggestionStreamItem =
  | { type: "paragraph"; text: string }
  | { type: "suggestion"; suggestion: ClauseSuggestion }
  | { type: "error"; message: string };

export const suggestionsActions = {
  /**
   * Generate AI-powered contract clause suggestions
   * @param content - The contract text to analyze
   * @param query - Optional user query to guide suggestions
   * @returns Promise with suggestions
   */
  async generateSuggestions(
    content: string,
    query?: string
  ): Promise<SuggestionsResponse> {
    return api.post<SuggestionsResponse>("/suggestions/generate", {
      content,
      query,
    });
  },

  /**
   * Same as generateSuggestions, but yields each suggestion as soon as it's
   * ready (newline-delimited JSON over a streamed response) instead of
   * waiting for the entire batch.
   */
  async *streamSuggestions(
    content: string,
    query?: string
  ): AsyncGenerator<SuggestionStreamItem> {
    const response = await fetch(`${api.baseUrl}/suggestions/generate/stream`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content, query }),
    });

    if (!response.ok || !response.body) {
      throw new Error(`Streaming suggestions failed (${response.status})`);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";

      for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed) continue;
        try {
          yield JSON.parse(trimmed) as SuggestionStreamItem;
        } catch {
          // Skip a malformed line rather than failing the whole stream.
        }
      }
    }

    const tail = buffer.trim();
    if (tail) {
      try {
        yield JSON.parse(tail) as SuggestionStreamItem;
      } catch {
        // ignore trailing malformed fragment
      }
    }
  },
};

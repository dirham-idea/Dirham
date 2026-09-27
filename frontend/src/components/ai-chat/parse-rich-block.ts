import type { DiagramBlock, RichBlock, SearchResultsBlock } from "./types";

const DERHAM_BLOCK_RE = /```derham\s*([\s\S]*?)```/;

function isSearchResultsBlock(value: unknown): value is SearchResultsBlock {
  return (
    !!value &&
    typeof value === "object" &&
    (value as { type?: unknown }).type === "search_results" &&
    Array.isArray((value as { results?: unknown }).results)
  );
}

function isDiagramBlock(value: unknown): value is DiagramBlock {
  return (
    !!value &&
    typeof value === "object" &&
    (value as { type?: unknown }).type === "diagram" &&
    Array.isArray((value as { items?: unknown }).items)
  );
}

/**
 * Splits the model's raw streamed text into (prose to display, parsed rich
 * block or null). The system prompt (backend/app/api/chat.py) asks Hermes
 * for at most one fenced ```derham block per message — this only trusts a
 * block that parses as one of our own known shapes, so a malformed or
 * unexpected block just falls back to showing the raw text instead of
 * crashing the render.
 */
export function parseRichBlock(raw: string): { text: string; richBlock: RichBlock | null } {
  const match = raw.match(DERHAM_BLOCK_RE);
  if (!match) return { text: raw, richBlock: null };

  const text = (raw.slice(0, match.index) + raw.slice((match.index ?? 0) + match[0].length)).trim();
  try {
    const parsed = JSON.parse(match[1].trim());
    if (isSearchResultsBlock(parsed) || isDiagramBlock(parsed)) {
      return { text, richBlock: parsed };
    }
  } catch {
    // Fall through — an incomplete block mid-stream is expected until the
    // closing ``` has actually arrived.
  }
  return { text: raw, richBlock: null };
}

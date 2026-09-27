// A tool call Hermes made while answering (get_contract, search_clauses,
// ...), surfaced live so the user sees the agent working instead of a
// blank screen until the final answer (#62 acceptance: "tool calls are
// visible as they happen").
export interface ToolCallTrace {
  name: string;
  arguments?: string;
}

export interface SearchResultItem {
  title: string;
  url: string;
  snippet?: string;
}

export interface SearchResultsBlock {
  type: "search_results";
  results: SearchResultItem[];
}

export interface TimelineItem {
  label: string;
  date?: string;
}

export interface DiagramBlock {
  type: "diagram";
  diagram_type: "timeline";
  title?: string;
  items: TimelineItem[];
}

export type RichBlock = SearchResultsBlock | DiagramBlock;

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: Date;
  toolCalls?: ToolCallTrace[];
  richBlock?: RichBlock;
  // Streaming assistant message still receiving tokens.
  isStreaming?: boolean;
  // Terminal failure for this turn (Hermes/LLM unreachable, etc).
  error?: string;
}

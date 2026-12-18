import { useQuery } from "@tanstack/react-query";
import { healthActions } from "../health";

export const healthKeys = {
  all: ["health"] as const,
  llm: () => [...healthKeys.all, "llm"] as const,
};

// LLM reachability can change between requests (Ollama restarting, a
// hosted provider blipping) — poll rather than checking once per page load.
const LLM_HEALTH_POLL_MS = 30_000;

export function useLlmHealth() {
  return useQuery({
    queryKey: healthKeys.llm(),
    queryFn: () => healthActions.getLlmHealth(),
    refetchInterval: LLM_HEALTH_POLL_MS,
    staleTime: LLM_HEALTH_POLL_MS,
    retry: 1,
  });
}

/**
 * Whether AI actions (suggestions, regenerate, extraction, compliance)
 * should be disabled right now, and why (PRD FR-AI-05).
 *
 * Fails open: if the health check itself hasn't resolved yet or errored,
 * this does NOT disable anything — only an explicit `reachable: false`
 * from the backend does. Otherwise a blip in the health endpoint alone
 * would create a dead button for a feature that might work fine.
 */
export function useAiActionsDisabled(): { disabled: boolean; reason?: string } {
  const { data } = useLlmHealth();

  // `?.` keeps the documented fail-open promise even when an older backend
  // or a proxy returns a payload without these blocks.
  if (data?.llm && data.llm.reachable === false) {
    return {
      disabled: true,
      reason:
        data.llm.error ||
        data.llm.note ||
        `The ${data.provider} model is unreachable right now.`,
    };
  }

  return { disabled: false };
}

/**
 * Whether AI Chat (Hermes Agent) should be disabled right now, and why
 * (FR-AI-10). Same fail-open behavior as useAiActionsDisabled — only an
 * explicit `reachable: false` for Hermes disables the input.
 */
export function useAiChatDisabled(): { disabled: boolean; reason?: string } {
  const { data } = useLlmHealth();

  if (data?.hermes && data.hermes.reachable === false) {
    return {
      disabled: true,
      reason: data.hermes.error || "The AI assistant is unreachable right now.",
    };
  }

  return { disabled: false };
}

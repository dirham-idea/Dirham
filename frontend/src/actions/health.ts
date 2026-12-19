import { api } from "./api";

export interface LlmProviderHealth {
  reachable: boolean;
  error?: string;
  note?: string;
  models_available?: string[];
  missing_models?: string[];
}

export interface QdrantHealth {
  reachable: boolean;
  error?: string;
}

export interface HermesHealth {
  reachable: boolean;
  error?: string;
}

export interface LlmHealthResponse {
  provider: string;
  model: string | null;
  embed_model: string;
  llm: LlmProviderHealth;
  qdrant: QdrantHealth;
  // AI Chat's engine (FR-AI-10) — separate from the LLM_PROVIDER pipeline
  // agents use, so the chat UI can disable itself independently.
  hermes: HermesHealth;
  // The provider calls go to right now: the primary, else the fallback
  // (FR-AI-11); null when neither answers. Absent on older backends.
  active?: string | null;
}

export const healthActions = {
  /**
   * Reachability of the configured LLM provider + Qdrant (backend
   * GET /health/llm). Used to disable AI actions with an explanation
   * instead of letting them fail silently or with a raw error (PRD FR-AI-05).
   */
  async getLlmHealth(): Promise<LlmHealthResponse> {
    return api.get<LlmHealthResponse>("/health/llm");
  },
};

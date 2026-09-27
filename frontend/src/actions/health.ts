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

export interface LlmHealthResponse {
  provider: string;
  model: string | null;
  embed_model: string;
  llm: LlmProviderHealth;
  qdrant: QdrantHealth;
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

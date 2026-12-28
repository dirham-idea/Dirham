import { api } from "./api";

export type IntegrationProvider = "webhook" | "hubspot" | "api";
export type IntegrationStatus = "connected" | "disconnected" | "error";

export interface Integration {
  provider: IntegrationProvider;
  status: IntegrationStatus;
  config: {
    url?: string | null;
    events?: string[];
    hint?: string | null;
  };
  last_synced_at: string | null;
  error: string | null;
}

// A PDF another application deposited with the org's API key (FR-INT-05).
export interface VaultDocument {
  reference: string;
  external_ref: string;
  doc_type: string;
  title: string;
  sha256: string;
  size: number;
  archived_at: string;
}

export type SyncLogStatus = "success" | "retrying" | "failed";

export interface SyncLogEntry {
  id: string;
  provider: IntegrationProvider;
  event_type: string;
  contract_id: string | null;
  status: SyncLogStatus;
  attempt: number;
  response_status: number | null;
  error: string | null;
  created_at: string;
}

// The events a webhook can subscribe to (FR-INT-01) — kept as a plain
// list here rather than importing the backend enum, since this is the
// only place the frontend needs to know the set.
export const WEBHOOK_EVENTS = ["contract.approved", "compliance.completed"] as const;

export const integrationsActions = {
  list(): Promise<Integration[]> {
    return api.get<Integration[]>("/integrations/");
  },

  getLogs(skip = 0, limit = 50): Promise<SyncLogEntry[]> {
    return api.get<SyncLogEntry[]>(`/integrations/logs?skip=${skip}&limit=${limit}`);
  },

  connectWebhook(url: string, events: string[], secret: string): Promise<Integration> {
    return api.post<Integration>("/integrations/webhook/connect", { url, events, secret });
  },

  disconnectWebhook(): Promise<{ status: string }> {
    return api.post<{ status: string }>("/integrations/webhook/disconnect");
  },

  getHubspotAuthorizeUrl(): Promise<{ authorize_url: string }> {
    return api.get<{ authorize_url: string }>("/integrations/hubspot/connect");
  },

  disconnectHubspot(): Promise<{ status: string }> {
    return api.post<{ status: string }>("/integrations/hubspot/disconnect");
  },

  createApiKey(): Promise<Integration & { api_key: string }> {
    return api.post<Integration & { api_key: string }>("/integrations/api/connect");
  },

  revokeApiKey(): Promise<{ status: string }> {
    return api.post<{ status: string }>("/integrations/api/disconnect");
  },

  listVaultDocuments(): Promise<VaultDocument[]> {
    return api.get<VaultDocument[]>("/integrations/api/documents");
  },

  getVaultDocumentFile(reference: string): Promise<Blob> {
    return api.getBlob(`/integrations/api/documents/${reference}/file`);
  },

  syncContract(contractId: string): Promise<{ status: string }> {
    return api.post<{ status: string }>(`/contract/${contractId}/sync`);
  },
};

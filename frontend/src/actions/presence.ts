import { api } from "./api";

export interface PresenceViewer {
  user_id: string;
  full_name: string;
}

export const presenceActions = {
  heartbeat(contractId: string): Promise<{ status: string }> {
    return api.post<{ status: string }>(`/contract/${contractId}/presence/heartbeat`);
  },

  streamUrl(contractId: string): string {
    return `${api.baseUrl}/contract/${contractId}/presence/stream`;
  },
};

import { api } from "./api";

export interface ActivityEntry {
  id: string;
  actor_id: string;
  action_type: string;
  target_type: string;
  target_id: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface VerifyResult {
  valid: boolean;
  broken_at: string | null;
  checked: number;
  guarantee: string;
}

export const activityActions = {
  getFeed(skip = 0, limit = 50): Promise<ActivityEntry[]> {
    return api.get<ActivityEntry[]>(`/activity/?skip=${skip}&limit=${limit}`);
  },

  verifyChain(): Promise<VerifyResult> {
    return api.get<VerifyResult>("/activity/verify");
  },

  getContractFeed(contractId: string, skip = 0, limit = 50): Promise<ActivityEntry[]> {
    return api.get<ActivityEntry[]>(
      `/contract/${contractId}/activity?skip=${skip}&limit=${limit}`
    );
  },
};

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

export interface ActivityFeedPage {
  items: ActivityEntry[];
  total: number;
}

export interface VerifyResult {
  valid: boolean;
  broken_at: string | null;
  checked: number;
  guarantee: string;
}

export interface ActivityFilters {
  actor_id?: string;
  action_type?: string;
  target_type?: string;
  target_id?: string;
  // ISO date strings — sent through as "from"/"to" query params.
  from?: string;
  to?: string;
}

function filterParams(filters?: ActivityFilters): URLSearchParams {
  const params = new URLSearchParams();
  if (filters) {
    for (const [key, value] of Object.entries(filters)) {
      if (value) params.set(key, value);
    }
  }
  return params;
}

export const activityActions = {
  getFeed(
    skip = 0,
    limit = 50,
    filters?: ActivityFilters
  ): Promise<ActivityFeedPage> {
    const params = filterParams(filters);
    params.set("skip", String(skip));
    params.set("limit", String(limit));
    return api.get<ActivityFeedPage>(`/activity/?${params.toString()}`);
  },

  verifyChain(): Promise<VerifyResult> {
    return api.get<VerifyResult>("/activity/verify");
  },

  // Admin-only on the server. Same filters as getFeed, no pagination —
  // an export is meant to include everything matching.
  async exportCsv(filters?: ActivityFilters): Promise<Blob> {
    const params = filterParams(filters);
    return api.getBlob(`/activity/export.csv?${params.toString()}`);
  },

  // Admin-only on the server. Omit `before` to use the org's configured
  // retention_days (see actions/settings.ts).
  purge(before?: string): Promise<{ purged_count: number; before: string }> {
    return api.post<{ purged_count: number; before: string }>("/activity/purge", {
      before,
    });
  },

  getContractFeed(contractId: string, skip = 0, limit = 50): Promise<ActivityEntry[]> {
    return api.get<ActivityEntry[]>(
      `/contract/${contractId}/activity?skip=${skip}&limit=${limit}`
    );
  },
};

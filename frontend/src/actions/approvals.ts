import { api } from "./api";

export type ApprovalStatus = "pending" | "approved" | "changes_requested";

export interface Approval {
  id: string;
  contract_id: string;
  reviewer_id: string;
  assigned_by: string;
  status: ApprovalStatus;
  comment: string | null;
  created_at: string;
  decided_at: string | null;
}

export const approvalsActions = {
  get(contractId: string): Promise<Approval | null> {
    return api.get<Approval | null>(`/contract/${contractId}/approval`);
  },

  assign(contractId: string, reviewerId: string): Promise<Approval> {
    return api.post<Approval>(`/contract/${contractId}/approval/assign`, {
      reviewer_id: reviewerId,
    });
  },

  decide(contractId: string, status: ApprovalStatus, comment?: string): Promise<Approval> {
    return api.put<Approval>(`/contract/${contractId}/approval/decide`, {
      status,
      comment: comment ?? null,
    });
  },

  // Real data for the profile page's "Pending Approvals" stat.
  getMinePendingCount(): Promise<{ count: number }> {
    return api.get<{ count: number }>("/approvals/mine/pending-count");
  },
};

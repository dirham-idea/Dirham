import { api } from "./api";

export type ApprovalStatus = "pending" | "approved" | "changes_requested" | "superseded";

export interface Approval {
  id: string;
  contract_id: string;
  reviewer_id: string;
  assigned_by: string;
  status: ApprovalStatus;
  comment: string | null;
  created_at: string;
  decided_at: string | null;
  version: number | null;
  superseded_by_version: number | null;
}

export type RequirementResultStatus = "met" | "partial" | "not_met" | "not_demonstrated" | "not_checked";

export interface RoundFinding {
  fingerprint: string;
  status: string;
  title: string | null;
  severity: string | null;
  clause_ids: string[];
  reason?: string | null;
  previous_decision?: string | null;
  previous_decision_by?: string | null;
}

export interface ClauseChange {
  kind: "unchanged" | "modified" | "removed" | "added";
  from_clause_id: string | null;
  to_clause_id: string | null;
  similarity: number | null;
  before: string | null;
  after: string | null;
}

export interface RoundTimelineRow {
  id: string;
  from_version: number;
  to_version: number;
  status: string;
  comparable: boolean;
  computed_at: string;
  counts: Record<string, number>;
  requirement_counts: Record<RequirementResultStatus, number>;
  requirement_check: "done" | "failed" | "none";
  unrequested_changes: number;
  uploaded_at: string | null;
  uploaded_by: string | null;
  approval_status: ApprovalStatus | null;
}

export interface RoundReport {
  id: string;
  from_version: number;
  to_version: number;
  status: string;
  error: string | null;
  comparable: boolean;
  reason: string | null;
  computed_at: string;
  requirements: {
    check: { status: "done" | "failed" | "none"; error?: string };
    counts: Record<RequirementResultStatus, number>;
    results: {
      requirement_id: string;
      status: RequirementResultStatus;
      expected?: string;
      clause_id: string | null;
      quote: string | null;
      explanation: string;
    }[];
  };
  findings: {
    counts: Record<string, number>;
    by_status: Record<string, RoundFinding[]>;
  };
  new_risks: RoundFinding[];
  unrequested_changes: ClauseChange[];
  clause_changes: ClauseChange[];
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

  listRounds(contractId: string): Promise<RoundTimelineRow[]> {
    return api.get<RoundTimelineRow[]>(`/contract/${contractId}/rounds`);
  },

  getRound(contractId: string, toVersion: number): Promise<RoundReport> {
    return api.get<RoundReport>(`/contract/${contractId}/rounds/${toVersion}`);
  },

  getLatestRound(contractId: string): Promise<RoundReport | null> {
    return api.get<RoundReport | null>(`/contract/${contractId}/rounds/latest`);
  },

  retryRequirementCheck(contractId: string): Promise<{ job_id: string }> {
    return api.post<{ job_id: string }>(`/contract/${contractId}/rounds/latest/requirements/retry`, {});
  },

  // Real data for the profile page's "Pending Approvals" stat.
  getMinePendingCount(): Promise<{ count: number }> {
    return api.get<{ count: number }>("/approvals/mine/pending-count");
  },
};

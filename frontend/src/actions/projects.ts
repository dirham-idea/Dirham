import { api } from "./api";

// L2 portfolio: payloads of /projects (backend services/projects.py).

export interface ProjectSummary {
  id: string;
  reference: string;
  name: string;
  client: string;
  contract_amount: number;
}

export type ProjectContractRole = "public" | "subcontract" | "cdd" | "order" | "case_document";

export interface ProjectContractRow {
  id: string;
  name: string;
  role: ProjectContractRole | null;
  counterparty: string | null;
  status: string;
  compliance_score: number | null;
  open_findings: number;
  top_finding: string | null;
}

export interface UnpaidItem {
  obligation_id: string;
  label: string;
  amount: number;
  due_date: string;
  days_late: number;
  interest: number;
  contract_id: string | null;
}

export interface DeadlineRow {
  obligation_id: string;
  kind: "deadline" | "price_revision" | "guarantee";
  label: string;
  due_date: string;
  days_left: number;
  contract_id: string | null;
  law_ref: string | null;
  meta: { index_change_pct?: number };
}

export interface ProjectDashboard {
  project: ProjectSummary;
  at_stake: {
    unpaid: number;
    interest: number;
    guarantees: number;
    cdd_risk: number;
    total: number;
  };
  avenants: {
    count: number;
    total: number;
    share: number;
    threshold: number;
    headroom: number;
    needs_review: boolean;
    items: { label: string; amount: number; date: string; contract_id: string | null }[];
    law_ref: string;
  };
  unpaid: {
    items: UnpaidItem[];
    total: number;
    interest: number;
    oldest_days: number;
    law_ref: string;
  };
  guarantees: {
    count: number;
    total: number;
    next_release: string | null;
    release_label: string | null;
    law_ref: string;
  };
  cdds: {
    total: number;
    flagged: number;
    flagged_ids: string[];
    risk: number;
    law_ref: string;
  };
  deadlines: DeadlineRow[];
  tree: Record<ProjectContractRole, number>;
  contracts: ProjectContractRow[];
  computed_at: string;
}

export const projectActions = {
  listProjects(): Promise<ProjectSummary[]> {
    return api.get<ProjectSummary[]>("/projects/");
  },

  getDashboard(id: string): Promise<ProjectDashboard> {
    return api.get<ProjectDashboard>(`/projects/${id}`);
  },

  claimLetter(projectId: string, obligationId: string): Promise<{ obligation_id: string; text: string }> {
    return api.post(`/projects/${projectId}/obligations/${obligationId}/claim-letter`);
  },
};

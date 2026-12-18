import { api } from "./api";

// FR-REV-05: the owner's decision on one finding. It never changes the
// finding: a dismissed one keeps its verdict and is shown as dismissed.
export type DecisionKind = "must_fix" | "acceptable" | "negotiate" | "false_positive";

export const DISMISSING: DecisionKind[] = ["acceptable", "false_positive"];

export interface FindingDecision {
  id: string;
  version: number;
  fingerprint: string;
  decision: DecisionKind;
  justification: string | null;
  author_id: string;
  author_name: string | null;
  carried_from_version: number | null;
  updated_at: string;
}

export interface DecisionsResponse {
  version: number | null;
  decisions: FindingDecision[];
}

// FR-REV-06: what the owner expects from the next version.
export interface OwnerRequirement {
  id: string;
  for_version: number;
  target_clause_id: string | null;
  target_topic: string | null;
  expected: string;
  bound: { fact: string; op: string; value: number; unit?: string | null } | null;
  author_id: string;
  updated_at: string;
}

export interface RequirementInput {
  target_clause_id?: string | null;
  target_topic?: string | null;
  expected: string;
}

export const reviewRoundActions = {
  getDecisions(contractId: string): Promise<DecisionsResponse> {
    return api.get<DecisionsResponse>(`/contract/${contractId}/decisions`);
  },

  putDecision(
    contractId: string,
    fingerprint: string,
    body: { decision: DecisionKind; justification?: string | null }
  ): Promise<FindingDecision> {
    return api.put<FindingDecision>(
      `/contract/${contractId}/findings/${encodeURIComponent(fingerprint)}/decision`,
      body
    );
  },

  clearDecision(contractId: string, fingerprint: string): Promise<{ status: string }> {
    return api.delete<{ status: string }>(
      `/contract/${contractId}/findings/${encodeURIComponent(fingerprint)}/decision`
    );
  },

  getRequirements(contractId: string): Promise<OwnerRequirement[]> {
    return api.get<OwnerRequirement[]>(`/contract/${contractId}/requirements`);
  },

  createRequirement(contractId: string, body: RequirementInput): Promise<OwnerRequirement> {
    return api.post<OwnerRequirement>(`/contract/${contractId}/requirements`, body);
  },

  deleteRequirement(contractId: string, requirementId: string): Promise<{ status: string }> {
    return api.delete<{ status: string }>(`/contract/${contractId}/requirements/${requirementId}`);
  },
};

import { api } from "./api";

// Lawyer hand-off: a contract and its findings sent to a partner lawyer
// (Law 13-07: Dirham is a document tool, the opinion is the lawyer's).

export interface PartnerLawyer {
  id: string;
  name: string;
  firm: string;
  bar: string;
  city: string;
  domains: string[];
  specialties: string[];
  languages: string[];
  response_hours: number;
  fee_da: number;
  // The partner's practice covers the contract's law domain.
  match?: boolean;
}

export type HandoffStatus = "sent" | "in_review" | "validated" | "changes_requested" | "cancelled";

export interface HandoffEvent {
  status: HandoffStatus;
  at: string;
  by: string | null;
  label: string;
  note: string | null;
}

export interface HandoffFinding {
  finding_id: string;
  title: string;
  severity: string;
  articles: string[];
}

export interface LawyerHandoff {
  id: string;
  reference: string;
  contract_id: string;
  contract_name: string;
  partner: PartnerLawyer;
  requested_by_name: string | null;
  note: string | null;
  urgent: boolean;
  findings: HandoffFinding[];
  score_at_handoff: number | null;
  status: HandoffStatus;
  events: HandoffEvent[];
  opinion: string | null;
  due_at: string | null;
  created_at: string;
  updated_at: string;
}

export const OPEN_HANDOFF: HandoffStatus[] = ["sent", "in_review"];

export const handoffActions = {
  partners: (category?: string | null) =>
    api.request<PartnerLawyer[]>(`/handoffs/partners${category ? `?category=${encodeURIComponent(category)}` : ""}`),
  forContract: (contractId: string) => api.request<LawyerHandoff[]>(`/contract/${contractId}/handoffs`),
  all: () => api.request<LawyerHandoff[]>("/handoffs"),
  create: (contractId: string, body: { partner_id: string; finding_ids: string[]; note?: string; urgent?: boolean }) =>
    api.request<LawyerHandoff>(`/contract/${contractId}/handoffs`, { method: "POST", body: JSON.stringify(body) }),
  markInReview: (id: string) => api.request<LawyerHandoff>(`/handoffs/${id}/review`, { method: "POST" }),
  recordOpinion: (id: string, body: { verdict: "validated" | "changes_requested"; note?: string }) =>
    api.request<LawyerHandoff>(`/handoffs/${id}/opinion`, { method: "POST", body: JSON.stringify(body) }),
  cancel: (id: string) => api.request<LawyerHandoff>(`/handoffs/${id}/cancel`, { method: "POST" }),
};

export const handoffKeys = {
  contract: (id: string) => ["handoffs", "contract", id] as const,
  partners: (category?: string | null) => ["handoffs", "partners", category ?? ""] as const,
};

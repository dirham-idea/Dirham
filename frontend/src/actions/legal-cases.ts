import { api } from "./api";

// Dirham Lawyer: payloads of /legal-cases (backend api/legal_cases.py).

export type HighlightKind = "party" | "date" | "amount" | "place" | "claim" | "fact" | "reference";

export interface Highlight {
  start: number;
  end: number;
  kind: HighlightKind;
  field?: string | null;
  value?: string | null;
  label?: string | null;
}

export interface CaseField {
  key: string;
  label: string;
  label_ar: string;
  kind: HighlightKind;
  required: boolean;
}

export interface CaseDeadlineRule {
  deadline_id: string;
  label: string;
  from_field: string;
  months: number;
  days: number;
  basis: string;
  verified: boolean;
}

export interface CaseType {
  slug: string;
  label: string;
  label_ar: string;
  law_domain: string;
  description: string;
  prerequisite: string | null;
  fields: CaseField[];
  documents: { template_id: string; title: string; title_ar: string }[];
  deadlines: CaseDeadlineRule[];
}

export interface LegalCase {
  id: string;
  client_name: string;
  case_type: string | null;
  intake_text: string;
  highlights: Highlight[];
  fields: Record<string, string>;
  analysis: {
    status: "none" | "running" | "done" | "failed";
    job_id: string | null;
    error: string | null;
    suggested_case_type: string | null;
    dropped: number;
    updated_at: string | null;
  };
  status: "intake" | "opened";
  project_id: string | null;
  document_ids: string[];
  missing_required: string[];
  opened_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface CaseDeadline {
  deadline_id: string;
  label: string;
  from_field: string;
  basis: string;
  verified: boolean;
  due_date: string | null;
  days_left: number | null;
}

export interface RenderedDocument {
  template_id: string;
  title: string;
  title_ar: string;
  sections: { heading: string; text: string }[];
  missing: string[];
}

export interface CasePreview {
  case_type: string | null;
  prerequisite: string | null;
  missing_required: string[];
  documents: RenderedDocument[];
  deadlines: CaseDeadline[];
}

export interface CasePatch {
  client_name?: string;
  intake_text?: string;
  case_type?: string;
  fields?: Record<string, string>;
  highlights?: Highlight[];
}

const json = (body: unknown) => ({ body: JSON.stringify(body) });

export const legalCaseActions = {
  catalog: () => api.request<{ case_types: CaseType[]; highlight_kinds: HighlightKind[] }>("/legal-cases/catalog"),
  list: () => api.request<LegalCase[]>("/legal-cases"),
  get: (id: string) => api.request<LegalCase>(`/legal-cases/${id}`),
  create: (body: { client_name: string; intake_text: string; case_type?: string }) =>
    api.request<LegalCase>("/legal-cases", { method: "POST", ...json(body) }),
  update: (id: string, body: CasePatch) =>
    api.request<LegalCase>(`/legal-cases/${id}`, { method: "PATCH", ...json(body) }),
  remove: (id: string) => api.request<{ deleted: boolean }>(`/legal-cases/${id}`, { method: "DELETE" }),
  analyze: (id: string) => api.request<{ job_id: string }>(`/legal-cases/${id}/analyze`, { method: "POST" }),
  preview: (id: string) => api.request<CasePreview>(`/legal-cases/${id}/preview`),
  open: (id: string) =>
    api.request<{ case: LegalCase; project_id: string; document_ids: string[] }>(`/legal-cases/${id}/open`, {
      method: "POST",
    }),
};

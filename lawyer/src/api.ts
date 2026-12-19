// The Dirham backend, as this app uses it: cookie session (/auth) and the
// lawyer's cases (/legal-cases). Types mirror backend/app/api/legal_cases.py.

export const API = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

export type Kind = "party" | "date" | "amount" | "place" | "claim" | "fact" | "reference";

export interface User {
  id: string;
  email: string;
  full_name: string;
}

export interface Highlight {
  start: number;
  end: number;
  kind: Kind;
  field?: string | null;
  value?: string | null;
  label?: string | null;
}

export interface CaseField {
  key: string;
  label: string;
  label_ar: string;
  kind: Kind;
  type: "text" | "textarea" | "date" | "number" | "select";
  required: boolean;
  // What to ask the client when this fact is missing (from the template).
  question: string;
  // The templates that print it.
  documents: string[];
}

export interface ToAsk {
  key: string;
  label: string;
  label_ar: string;
  question: string;
  required: boolean;
  documents: string[];
}

export interface CaseType {
  slug: string;
  label: string;
  label_ar: string;
  description: string;
  prerequisite: string | null;
  fields: CaseField[];
  documents: { template_id: string; title: string; title_ar: string }[];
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
    stage: "transcribing" | "reading" | null;
    error: string | null;
    suggested_case_type: string | null;
    dropped: number;
  };
  status: "intake" | "opened";
  project_id: string | null;
  document_ids: string[];
  missing_required: string[];
  updated_at: string;
  // Live interview
  transcript: TranscriptLine[];
  field_sources: Record<string, "ai" | "lawyer">;
  field_quotes: Record<string, string>;
  live_questions: LiveQuestion[];
  asked_fields: string[];
  alerts: string[];
  to_ask: ToAsk[];
}

export type Speaker = "lawyer" | "client";

export interface TranscriptLine {
  speaker: Speaker | null;
  text: string;
  at: string;
}

export interface LiveQuestion {
  id: string;
  question: string;
  status: "open" | "asked" | "answered";
}

export interface Deadline {
  deadline_id: string;
  label: string;
  from_field: string;
  basis: string;
  verified: boolean;
  due_date: string | null;
  days_left: number | null;
}

export interface Preview {
  prerequisite: string | null;
  missing_required: string[];
  to_ask: ToAsk[];
  documents: { template_id: string; title: string; sections: { heading: string; text: string }[]; missing: string[] }[];
  deadlines: Deadline[];
}

export class ApiError extends Error {
  constructor(public status: number, message: string, public details?: Record<string, unknown>) {
    super(message);
  }
}

let refreshing: Promise<boolean> | null = null;

function refresh(): Promise<boolean> {
  refreshing ??= fetch(`${API}/auth/refresh`, { method: "POST", credentials: "include" })
    .then((r) => r.ok)
    .catch(() => false)
    .finally(() => (refreshing = null));
  return refreshing;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const go = () =>
    fetch(`${API}${path}`, {
      ...init,
      credentials: "include",
      // A FormData body sets its own multipart Content-Type.
      headers: init.body instanceof FormData ? init.headers : { "Content-Type": "application/json", ...init.headers },
    });
  let res: Response;
  try {
    res = await go();
    if (res.status === 401 && !path.startsWith("/auth/") && (await refresh())) res = await go();
  } catch {
    throw new ApiError(0, "Pas de connexion au serveur.");
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new ApiError(res.status, body?.error?.message ?? `Erreur ${res.status}`, body?.error?.extra_details);
  }
  return res.json();
}

const body = (b: unknown, method = "POST") => ({ method, body: JSON.stringify(b) });

export const api = {
  me: () => request<User>("/auth/me"),
  login: (email: string, password: string) => request<User>("/auth/login", body({ email, password })),
  register: (full_name: string, email: string, password: string) =>
    request<User>("/auth/register", body({ full_name, email, password })),
  logout: () => request<unknown>("/auth/logout", { method: "POST" }),

  catalog: () => request<{ case_types: CaseType[] }>("/legal-cases/catalog"),
  cases: () => request<LegalCase[]>("/legal-cases"),
  case: (id: string) => request<LegalCase>(`/legal-cases/${id}`),
  create: (client_name: string, intake_text: string) => request<LegalCase>("/legal-cases", body({ client_name, intake_text })),
  update: (id: string, patch: Partial<Pick<LegalCase, "client_name" | "intake_text" | "case_type" | "fields" | "highlights">> & { fill_source?: "ai" }) =>
    request<LegalCase>(`/legal-cases/${id}`, body(patch, "PATCH")),
  record: (id: string, audio: Blob, language: string | null) => {
    const form = new FormData();
    const ext = audio.type.includes("mp4") ? "m4a" : audio.type.includes("ogg") ? "ogg" : "webm";
    form.append("file", audio, `entretien.${ext}`);
    if (language) form.append("language", language);
    return request<{ job_id: string }>(`/legal-cases/${id}/recording`, { method: "POST", body: form });
  },
  analyze: (id: string) => request<{ job_id: string }>(`/legal-cases/${id}/analyze`, { method: "POST" }),
  preview: (id: string) => request<Preview>(`/legal-cases/${id}/preview`),
  // Live interview
  scribeToken: () => request<{ token: string }>("/legal-cases/live/scribe-token"),
  demoAgent: () => request<{ signed_url: string }>("/legal-cases/live/demo-agent"),
  transcribe: (id: string, lines: { speaker: Speaker | null; text: string }[]) =>
    request<LegalCase>(`/legal-cases/${id}/transcript`, body({ lines })),
  liveRead: (id: string) => request<LegalCase>(`/legal-cases/${id}/live-read`, { method: "POST" }),
  open: (id: string) => request<{ case: LegalCase; project_id: string }>(`/legal-cases/${id}/open`, { method: "POST" }),
};

export const errorText = (e: unknown) => (e instanceof Error ? e.message : "Une erreur est survenue.");

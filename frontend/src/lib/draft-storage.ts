import type { ClauseSuggestion } from "@/lib/mocks";

const DRAFT_KEY = "cip:contract-draft";

export type PipelineStep = "segmentation" | "compliance";

export interface StoredDraft {
  content: string;
  metadata: { title: string; category: string };
  savedAt: string;
  // Persisted so a page reload (HMR during dev, or a real browser refresh)
  // doesn't throw away already-generated suggestions and trigger a fresh,
  // slow regeneration for content that hasn't actually changed.
  suggestions?: ClauseSuggestion[];
  suggestionsParagraph?: string;
  insertedSuggestionIds?: string[];
  // Tracks an in-flight processing job so navigating away mid-pipeline and
  // coming back resumes watching the real backend job instead of silently
  // resetting to a blank draft (the job itself keeps running server-side
  // regardless — this is purely about the UI knowing to reconnect to it).
  contractId?: string;
  contractData?: unknown;
  activeStep?: PipelineStep;
  activeJobId?: string;
  clausesData?: unknown;
  complianceData?: unknown;
}

export function loadDraft(): StoredDraft | null {
  try {
    const raw = localStorage.getItem(DRAFT_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as StoredDraft;
    if (typeof parsed.content !== "string") return null;
    return parsed;
  } catch {
    return null;
  }
}

export function saveDraft(draft: Omit<StoredDraft, "savedAt">) {
  try {
    localStorage.setItem(
      DRAFT_KEY,
      JSON.stringify({ ...draft, savedAt: new Date().toISOString() })
    );
  } catch {
    // localStorage unavailable (private browsing, quota, etc.) — fail silently,
    // autosave is a convenience, not a hard requirement.
  }
}

// Merges onto whatever draft already exists instead of replacing it wholesale
// — lets pipeline-state updates (contractId, activeJobId, ...) coexist with
// the separately-debounced content/suggestions autosave without either one
// clobbering the other's most recent write.
export function updateDraft(partial: Partial<Omit<StoredDraft, "savedAt">>) {
  const current = loadDraft();
  saveDraft({
    content: current?.content ?? "",
    metadata: current?.metadata ?? { title: "", category: "" },
    ...current,
    ...partial,
  });
}

export function clearDraft() {
  try {
    localStorage.removeItem(DRAFT_KEY);
  } catch {
    // ignore
  }
}

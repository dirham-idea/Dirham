import type { ClauseSuggestion } from "@/lib/mocks";

const DRAFT_KEY = "cip:contract-draft";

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

export function clearDraft() {
  try {
    localStorage.removeItem(DRAFT_KEY);
  } catch {
    // ignore
  }
}

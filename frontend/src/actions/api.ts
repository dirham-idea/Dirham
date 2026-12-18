// API configuration and base setup
const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

export interface ApiError {
  error: {
    message: string;
    code: number;
    extra_details?: Record<string, unknown>;
  };
}

// Helper function to extract error message from Error object
export function extractErrorMessage(error: unknown): string {
  if (error instanceof Error) {
    try {
      const parsed = JSON.parse(error.message);
      if (parsed.error?.message) {
        return parsed.error.message;
      }
    } catch {
      // If parsing fails, return the original message
      return error.message;
    }
    return error.message;
  }
  return "An unexpected error occurred";
}

// A stale-version save (see backend's ContractVersionConflict) needs its
// own UI — a reload prompt, not a generic error toast — so callers need
// to tell it apart from every other kind of failure.
export interface VersionConflict {
  currentVersion: number;
  // #81: the actual conflicting state, not just the version number — lets
  // the conflict-resolution dialog diff against real content instead of
  // forcing a bare reload that discards the caller's unsaved draft.
  currentContent: string | null;
  currentName: string | null;
  currentCategory: string | null;
}

export function getVersionConflict(error: unknown): VersionConflict | null {
  if (!(error instanceof Error)) return null;
  try {
    const parsed: ApiError = JSON.parse(error.message);
    const details = parsed.error?.extra_details;
    if (parsed.error?.code === 409 && details && "current_version" in details) {
      return {
        currentVersion: details.current_version as number,
        currentContent: (details.current_content as string) ?? null,
        currentName: (details.current_name as string) ?? null,
        currentCategory: (details.current_category as string) ?? null,
      };
    }
  } catch {
    // Not a structured API error — can't be a version conflict.
  }
  return null;
}

// FR-REV-07: approval refused while critical findings have no owner decision.
export function getUndecidedCritical(error: unknown): string[] | null {
  if (!(error instanceof Error)) return null;
  try {
    const parsed: ApiError = JSON.parse(error.message);
    const fps = parsed.error?.extra_details?.fingerprints;
    if (parsed.error?.code === 409 && Array.isArray(fps)) return fps as string[];
  } catch {
    // Not a structured API error.
  }
  return null;
}

let refreshPromise: Promise<boolean> | null = null;

export async function refreshSession(): Promise<boolean> {
  if (!refreshPromise) {
    refreshPromise = fetch(`${API_BASE_URL}/auth/refresh`, {
      method: "POST",
      credentials: "include",
    })
      .then((res) => res.ok)
      .catch(() => false)
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

export const api = {
  baseUrl: API_BASE_URL,

  async request<T>(endpoint: string, options?: RequestInit): Promise<T> {
    const url = `${API_BASE_URL}${endpoint}`;

    const doFetch = () =>
      fetch(url, {
        ...options,
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          ...options?.headers,
        },
      });

    let response = await doFetch();

    if (
      response.status === 401 &&
      !endpoint.startsWith("/auth/") &&
      (await refreshSession())
    ) {
      response = await doFetch();
    }

    if (!response.ok) {
      const error: ApiError = await response.json().catch(() => ({
        error: {
          message: "Unknown error occurred",
          code: response.status,
        },
      }));
      throw new Error(JSON.stringify(error));
    }

    return response.json();
  },

  // For an export/download endpoint — same auth/refresh handling as
  // request(), but the response body is a file, not JSON.
  async getBlob(endpoint: string): Promise<Blob> {
    const url = `${API_BASE_URL}${endpoint}`;
    const doFetch = () => fetch(url, { credentials: "include" });

    let response = await doFetch();
    if (response.status === 401 && (await refreshSession())) {
      response = await doFetch();
    }
    if (!response.ok) {
      throw new Error(`Export failed (${response.status})`);
    }
    return response.blob();
  },

  get<T>(endpoint: string, options?: RequestInit): Promise<T> {
    return this.request<T>(endpoint, { ...options, method: "GET" });
  },

  post<T>(endpoint: string, data?: unknown, options?: RequestInit): Promise<T> {
    return this.request<T>(endpoint, {
      ...options,
      method: "POST",
      body: data ? JSON.stringify(data) : undefined,
    });
  },

  put<T>(endpoint: string, data?: unknown, options?: RequestInit): Promise<T> {
    return this.request<T>(endpoint, {
      ...options,
      method: "PUT",
      body: data ? JSON.stringify(data) : undefined,
    });
  },

  patch<T>(endpoint: string, data?: unknown, options?: RequestInit): Promise<T> {
    return this.request<T>(endpoint, {
      ...options,
      method: "PATCH",
      body: data ? JSON.stringify(data) : undefined,
    });
  },

  delete<T>(endpoint: string, options?: RequestInit): Promise<T> {
    return this.request<T>(endpoint, { ...options, method: "DELETE" });
  },
};

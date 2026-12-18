import { api } from "./api";

export interface JoPageImage {
  blob: Blob;
  page: number;
  pages: number;
  quoteFound: boolean;
}

/** The real Journal Officiel page behind a citation, rendered by the backend
 * from the JO's own PDF with the quote highlighted (FR-LAW-18). */
export async function fetchJoPage(url: string, page?: number, quote?: string | null): Promise<JoPageImage> {
  const params = new URLSearchParams({ url });
  if (page) params.set("page", String(page));
  if (quote) params.set("q", quote.slice(0, 1500));
  const response = await fetch(`${api.baseUrl}/law/page-image?${params}`, { credentials: "include" });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.error?.message || `The Journal Officiel page could not be loaded (${response.status})`);
  }
  return {
    blob: await response.blob(),
    page: Number(response.headers.get("X-Page") || page || 1),
    pages: Number(response.headers.get("X-Pages") || 0),
    quoteFound: response.headers.get("X-Quote-Found") === "1",
  };
}

/** The page a JO link points at (`…pdf#page=18`), 1 when it names none. */
export function joLinkPage(url: string): number {
  const m = /[#&]page=(\d+)/.exec(url);
  return m ? Number(m[1]) : 1;
}

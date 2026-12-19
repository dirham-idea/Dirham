// The demo interview: a voice agent plays the lawyer, the presenter plays the
// client and reads these lines. Each client line carries the fills it should
// produce, used only when the live reader is late or down on stage (after
// FALLBACK_MS), never outside the demo.

export const FALLBACK_MS = 6000;
export const DEMO_CLIENT = "Nouveau client";

export interface ClientLine {
  text: string;
  fills: Record<string, string>;
  // Proposes this case type once heard.
  caseType?: string;
}

export const SCRIPT: ClientLine[] = [
  { text: "أنا كريم بلعيد.", fills: { client_name: "Karim Belaïd" } },
  {
    text: "كنت نخدم chef de chantier عند Batimed فـ Bab Ezzouar، من mars 2021.",
    fills: { opponent_name: "Batimed SARL", job_title: "Chef de chantier", hire_date: "2021-03" },
    caseType: "labor",
  },
  {
    text: "ثمانين ألف دينار. و نهار 2 décembre، الـ patron قالي ما تزيدش تجي، بلا lettre، بلا préavis.",
    fills: {
      monthly_salary: "80000",
      dismissal_date: "2026-12-02",
      facts_summary:
        "Le client était chef de chantier chez Batimed SARL à Bab Ezzouar depuis mars 2021, pour 80 000 DA par mois. Le 2 décembre 2026, son employeur lui a dit oralement de ne plus revenir, sans lettre ni préavis.",
    },
  },
  {
    text: "عندي le contrat و les fiches de paie تاع ثلاث شهور.",
    fills: {
      facts_summary:
        "Le client était chef de chantier chez Batimed SARL à Bab Ezzouar depuis mars 2021, pour 80 000 DA par mois. Le 2 décembre 2026, son employeur lui a dit oralement de ne plus revenir, sans lettre ni préavis. Il dispose de son contrat de travail et de trois fiches de paie.",
    },
  },
  { text: "لالا، مازال.", fills: {} },
  { text: "نحب نرجع لخدمتي، ولا يخلصوني حقي.", fills: { client_request: "Réintégration dans son poste ou, à défaut, indemnisation." } },
];

// Arabic and French words of a line, without punctuation or diacritics.
const words = (s: string) =>
  s
    .toLowerCase()
    .replace(/[\u064B-\u065F\u0670]/g, "")
    .replace(/[أإآ]/g, "ا")
    .replace(/ة/g, "ه")
    .split(/[^\p{L}\p{N}]+/u)
    .filter((w) => w.length > 1);

/** The script line a heard client sentence is, from `from` on, or -1. */
export function matchLine(heard: string, from: number): number {
  const h = new Set(words(heard));
  let best = -1;
  let score = 0;
  for (let i = from; i < Math.min(SCRIPT.length, from + 3); i++) {
    const w = words(SCRIPT[i].text);
    const s = w.filter((x) => h.has(x)).length / Math.max(w.length, 1);
    if (s > score) (best = i), (score = s);
  }
  // Short lines ("لالا، مازال") need less overlap to count.
  return score >= 0.34 ? best : -1;
}

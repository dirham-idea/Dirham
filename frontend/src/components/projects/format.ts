// French money and date formatting for the dossier (project) screens.

export function formatMDA(value: number, digits = 1): string {
  if (Math.abs(value) >= 1_000_000_000) {
    return `${(value / 1_000_000_000).toLocaleString("fr-FR", { maximumFractionDigits: 2 })} Md DA`;
  }
  const millions = value / 1_000_000;
  return `${millions.toLocaleString("fr-FR", { maximumFractionDigits: digits })} M DA`;
}

export function formatDA(value: number): string {
  return `${Math.round(value).toLocaleString("fr-FR")} DA`;
}

export function formatPct(share: number): string {
  return `${Math.round(share * 100)} %`;
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "long" });
}

export function inDays(days: number): string {
  if (days <= 0) return "aujourd'hui";
  if (days === 1) return "demain";
  return `dans ${days} jours`;
}

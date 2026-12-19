import type { ContractTemplateSummary, DraftValues } from "@/actions/drafting";

// Reading a spreadsheet export in the browser: the file never leaves the
// page as a file, only the mapped rows go to the batch endpoint.

export interface ParsedCsv {
  headers: string[];
  rows: string[][];
}

/** RFC 4180-ish: quoted cells with "" escapes and line breaks, a BOM, CRLF,
 * and the delimiter Excel picks by locale (";" in French, "," otherwise). */
export function parseCsv(text: string): ParsedCsv {
  const src = text.replace(/^\uFEFF/, "");
  const firstLine = src.split(/\r?\n/, 1)[0] ?? "";
  const delim = [";", ",", "\t"].reduce((best, d) =>
    firstLine.split(d).length > firstLine.split(best).length ? d : best,
  );
  const out: string[][] = [];
  let row: string[] = [];
  let cell = "";
  let quoted = false;
  for (let i = 0; i < src.length; i++) {
    const c = src[i];
    if (quoted) {
      if (c === '"' && src[i + 1] === '"') {
        cell += '"';
        i++;
      } else if (c === '"') quoted = false;
      else cell += c;
    } else if (c === '"' && cell === "") quoted = true;
    else if (c === delim) {
      row.push(cell);
      cell = "";
    } else if (c === "\n" || c === "\r") {
      if (c === "\r" && src[i + 1] === "\n") i++;
      row.push(cell);
      cell = "";
      if (row.some((v) => v.trim() !== "")) out.push(row);
      row = [];
    } else cell += c;
  }
  row.push(cell);
  if (row.some((v) => v.trim() !== "")) out.push(row);
  const [headers = [], ...rows] = out;
  return { headers: headers.map((h) => h.trim()), rows };
}

const norm = (s: string) =>
  s
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();

// What HR and purchasing exports usually call each form field.
const ALIASES: Record<string, string[]> = {
  salarie: ["nom complet", "nom et prenom", "nom prenom", "salarie", "employe", "travailleur"],
  salarie_naissance: ["date de naissance", "naissance", "ne le"],
  salarie_adresse: ["adresse", "adresse du salarie", "domicile"],
  poste: ["poste", "fonction", "emploi", "metier"],
  motif: ["motif", "motif du cdd", "motif du recours"],
  date_debut: ["date de debut", "debut", "date d embauche", "embauche"],
  date_fin: ["date de fin", "fin", "fin prevue"],
  essai_mois: ["periode d essai", "essai"],
  amplitude: ["amplitude", "amplitude journaliere"],
  salaire: ["salaire", "salaire de base", "salaire mensuel"],
  sous_traitant: ["entreprise sous traitante", "sous traitant", "raison sociale", "entreprise"],
  sous_traitant_siege: ["siege", "siege social"],
  signataire: ["signataire", "representant"],
  signataire_nationalite: ["nationalite", "nationalite du signataire"],
  prestations: ["prestations", "objet", "travaux"],
  montant: ["montant", "montant ttc"],
  delai_mois: ["delai", "delai mois"],
  penalite_taux: ["penalite", "penalites"],
  penalite_plafond: ["plafond", "plafond penalites"],
  retenue_garantie: ["retenue", "retenue de garantie"],
};

/** Field key -> column index, by header name: the key itself, its label,
 * then the usual aliases (whole name first, then a header that starts with
 * one). A column is used once. */
export function autoMap(template: ContractTemplateSummary, headers: string[]): Record<string, number | null> {
  const hs = headers.map(norm);
  const used = new Set<number>();
  const out: Record<string, number | null> = {};
  for (const f of template.fields) {
    const names = [f.key.replace(/_/g, " "), f.label_fr, ...(ALIASES[f.key] ?? [])].map(norm);
    let idx = hs.findIndex((h, i) => !used.has(i) && names.includes(h));
    if (idx < 0) idx = hs.findIndex((h, i) => !used.has(i) && names.some((n) => n.length > 4 && h.startsWith(n)));
    out[f.key] = idx >= 0 ? idx : null;
    if (idx >= 0) used.add(idx);
  }
  return out;
}

export function mapRows(rows: string[][], mapping: Record<string, number | null>): DraftValues[] {
  return rows.map((r) => {
    const v: DraftValues = {};
    for (const [key, idx] of Object.entries(mapping)) {
      if (idx != null && r[idx] != null && r[idx].trim() !== "") v[key] = r[idx].trim();
    }
    return v;
  });
}

const csvCell = (v: unknown) => {
  const s = v == null ? "" : String(v);
  return /[;"\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};
const frDate = (v: unknown) => (typeof v === "string" && /^\d{4}-\d{2}-\d{2}$/.test(v) ? v.split("-").reverse().join("/") : v);

/** A blank sheet for a template: one column per form field, headed by its
 * label (so the import maps it back on its own), and one filled example row
 * from the template's compliant example. ";" and a BOM so French Excel opens
 * it in columns with its accents; Google Sheets and LibreOffice read it too. */
export function templateCsv(template: ContractTemplateSummary): string {
  const example = template.examples.find((e) => e.id === "conforme") ?? template.examples[0];
  const header = template.fields.map((f) => f.label_fr + (f.required && f.default == null ? " *" : ""));
  const row = template.fields.map((f) => {
    const v = example?.values[f.key] ?? f.default;
    return f.type === "date" ? frDate(v) : v;
  });
  return "\uFEFF" + [header, row].map((r) => r.map(csvCell).join(";")).join("\r\n") + "\r\n";
}

export function downloadText(fileName: string, text: string, type = "text/csv;charset=utf-8") {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = Object.assign(document.createElement("a"), { href: url, download: fileName });
  a.click();
  URL.revokeObjectURL(url);
}

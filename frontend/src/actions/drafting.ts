import { api } from "./api";

// FR-DRAFT-01..03 (#30): contract templates whose clauses rest on law articles.

export interface TemplateFieldLimit {
  law_id: string;
  number: number;
  article_id: string;
  quote: string | null;
  max: number | null;
  min: number | null;
}

export interface TemplateField {
  key: string;
  label_fr: string;
  type: "text" | "date" | "number" | "select";
  required: boolean;
  default: string | number | null;
  options: string[];
  limit: TemplateFieldLimit | null;
}

export interface TemplateElement {
  id: string;
  label: string;
  severity: string;
  article_id: string;
  quote: string | null;
}

export interface ContractTemplateSummary {
  template_id: string;
  version: number;
  title: string;
  title_ar: string | null;
  description: string | null;
  category: string;
  law_domain: string;
  fields: TemplateField[];
  elements: TemplateElement[];
  clauses: { id: string; heading: string; elements: string[]; fields: string[] }[];
}

export interface ClauseArticle {
  article_id: string;
  law_id: string;
  number: number;
}

export interface DraftedClause {
  clause_id: string;
  heading: string;
  text: string;
  elements: string[];
  articles: ClauseArticle[];
}

export interface DraftChecklistItem {
  id: string;
  label: string;
  article_id: string;
  quote: string | null;
  done: boolean;
  missing_fields: string[];
}

export interface DraftFieldError {
  key: string;
  message: string;
  article_id: string | null;
  quote: string | null;
}

export interface DraftPreview {
  clauses: DraftedClause[];
  checklist: DraftChecklistItem[];
  errors: DraftFieldError[];
}

export type DraftValues = Record<string, string | number>;

export const draftingActions = {
  listTemplates(): Promise<ContractTemplateSummary[]> {
    return api.get<ContractTemplateSummary[]>("/drafting/templates");
  },
  preview(templateId: string, values: DraftValues): Promise<DraftPreview> {
    return api.post<DraftPreview>(`/drafting/templates/${templateId}/preview`, { values });
  },
  create(templateId: string, values: DraftValues): Promise<{ contract_id: string; job_id: string }> {
    return api.post(`/drafting/templates/${templateId}/contracts`, { values });
  },
};

// "DZ-LOI-90-11-art-12" -> "Loi 90-11, art. 12"
export function articleLabel(articleId: string): string {
  const m = articleId.match(/^[A-Z]{2}-([A-Z]+)-(.+)-art-(\d+)$/);
  if (!m) return articleId;
  const kinds: Record<string, string> = { LOI: "Loi", DP: "Décret", ORD: "Ord.", DE: "Décret exéc." };
  const kind = kinds[m[1]] ?? m[1];
  return `${kind} ${m[2]}, art. ${m[3]}`;
}

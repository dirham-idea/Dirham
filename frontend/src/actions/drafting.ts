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

export interface FieldArticle {
  article_id: string;
  quote: string | null;
}

export interface TemplateField {
  key: string;
  label_fr: string;
  type: "text" | "textarea" | "date" | "number" | "select";
  required: boolean;
  default: string | number | null;
  options: string[];
  limit: TemplateFieldLimit | null;
  hint_fr: string | null;
  // The articles that require this value (its limit, the mentions it fills).
  articles: FieldArticle[];
}

export interface TemplateElement {
  id: string;
  label: string;
  severity: string;
  fields: string[];
  article_id: string;
  quote: string | null;
}

export interface TemplateExample {
  id: string;
  label: string;
  description: string | null;
  values: DraftValues;
}

// An article's stored text (copied from the JO), for hover cards.
export interface ArticleText {
  article_id: string;
  law_title: string | null;
  // Which version prevails, when the French and Arabic texts disagree.
  note?: string | null;
  number: number;
  text: string;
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
  examples: TemplateExample[];
  articles: Record<string, ArticleText>;
}

export interface ClauseArticle {
  article_id: string;
  law_id: string;
  number: number;
}

export type ClauseSegment = { text: string } | { field: string; value: string | null };

export interface DraftedClause {
  clause_id: string | null;
  template_clause: string;
  heading: string;
  text: string;
  segments: ClauseSegment[];
  elements: string[];
  articles: ClauseArticle[];
  fields: string[];
  // A clause made only of optional wording whose fields are empty: it will
  // not be in the contract.
  omitted: boolean;
}

export type ElementStatus = "pending" | "present" | "vague" | "missing";

export interface DraftChecklistItem {
  element_id: string;
  label: string;
  status: ElementStatus;
  severity: string;
  clause_id: string | null;
  article_id: string;
  quote: string | null;
  fields: string[];
}

export interface DraftFieldError {
  key: string;
  message: string;
  article_id: string | null;
  quote: string | null;
}

export interface DraftWarning {
  key: string;
  finding_id: string;
  severity: string;
  title: string;
  message: string;
  consequence: string | null;
  article_id: string;
  quote: string | null;
}

export interface DraftFinding {
  finding_id: string;
  severity: string;
  title: string;
  description: string;
  business_consequence: string | null;
  affected_clauses: { clause_id: string; heading: string | null }[];
  law_references: { article_id: string; quote: string | null }[];
}

export interface DraftPreview {
  clauses: DraftedClause[];
  checklist: { items: DraftChecklistItem[]; present: number; total: number };
  findings: DraftFinding[];
  warnings: DraftWarning[];
  errors: DraftFieldError[];
  complete: boolean;
}

export type DraftValues = Record<string, string | number>;

export interface DraftCreated {
  contract_id: string;
  job_id: string | null;
  compliance_score: number;
  findings: number;
}

export const draftingActions = {
  listTemplates(): Promise<ContractTemplateSummary[]> {
    return api.get<ContractTemplateSummary[]>("/drafting/templates");
  },
  preview(templateId: string, values: DraftValues): Promise<DraftPreview> {
    return api.post<DraftPreview>(`/drafting/templates/${templateId}/preview`, { values });
  },
  create(templateId: string, values: DraftValues, aiReview = false): Promise<DraftCreated> {
    return api.post(`/drafting/templates/${templateId}/contracts`, { values, ai_review: aiReview });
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

// ============= Batch creation (CSV or CRM) =============

export type BatchRowStatus = "ok" | "flagged" | "invalid";

export interface BatchRowResult {
  row: number;
  title: string;
  values: DraftValues;
  status: BatchRowStatus;
  errors: DraftFieldError[];
  score: number | null;
  findings: { finding_id: string; severity: string; title: string; article_id: string | null }[];
  contract_id?: string;
}

export interface BatchResult {
  dry_run: boolean;
  batch_id: string | null;
  summary: { total: number; ok: number; flagged: number; invalid: number };
  results: BatchRowResult[];
}

export interface CrmListSummary {
  id: string;
  label: string;
  object: string;
  template_id: string;
  count: number;
}

// A CRM (contacts, deals) or a recruitment tool (hired candidates).
export type SourceKind = "crm" | "ats";

export interface CrmSource {
  provider: string;
  label: string;
  kind: SourceKind;
  // What the import reads in that tool, in its own words.
  reads: string;
  portal: string;
  note: string;
  connected: boolean;
  sample: boolean;
  lists: CrmListSummary[];
}

export interface CrmList {
  id: string;
  label: string;
  object: string;
  template_id: string;
  portal: string;
  sample: boolean;
  provider: string;
  provider_label: string;
  kind: SourceKind;
  mapping: Record<string, string>;
  records: { id: string; properties: Record<string, unknown>; values: DraftValues }[];
}

export const batchActions = {
  run(
    templateId: string,
    body: {
      rows: DraftValues[];
      dry_run: boolean;
      project_id?: string | null;
      source?: { kind: "csv" | "crm"; label?: string };
    },
  ): Promise<BatchResult> {
    return api.post<BatchResult>(`/drafting/templates/${templateId}/batch`, body);
  },
  crmSources(): Promise<CrmSource[]> {
    return api.get<CrmSource[]>("/drafting/crm/sources");
  },
  crmList(provider: string, listId: string): Promise<CrmList> {
    return api.get<CrmList>(`/drafting/crm/${provider}/lists/${listId}`);
  },
};

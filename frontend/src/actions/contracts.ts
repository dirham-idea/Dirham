import { api, refreshSession } from "./api";
import { jobsActions, type JobUpdate } from "./jobs";

export type UploadProgress = {
  /** Bytes sent so far. */
  loaded: number;
  /** Total bytes of the request body. */
  total: number;
};

export type UploadOptions = {
  /** Called as the browser sends the file, with real byte counts. */
  onProgress?: (progress: UploadProgress) => void;
  /** Aborting it cancels the upload and rejects with an AbortError. */
  signal?: AbortSignal;
};

// fetch() can't report how much of a request body has been sent, so the
// upload goes through XMLHttpRequest, whose upload.onprogress gives the
// real byte counts. Same cookie auth and refresh-on-401 as api.request().
function sendFormData(formData: FormData, options: UploadOptions): Promise<{ status: number; body: string }> {
  return new Promise((resolve, reject) => {
    const { onProgress, signal } = options;
    if (signal?.aborted) {
      reject(new DOMException("Upload cancelled", "AbortError"));
      return;
    }
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${api.baseUrl}/contract/upload-contract`);
    xhr.withCredentials = true;
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress?.({ loaded: e.loaded, total: e.total });
    };
    xhr.onload = () => resolve({ status: xhr.status, body: xhr.responseText });
    xhr.onerror = () => reject(new Error("The upload failed. Check your connection and try again."));
    xhr.onabort = () => reject(new DOMException("Upload cancelled", "AbortError"));
    signal?.addEventListener("abort", () => xhr.abort(), { once: true });
    xhr.send(formData);
  });
}

async function uploadFormData(formData: FormData, options: UploadOptions = {}): Promise<ContractDocument> {
  let response = await sendFormData(formData, options);

  if (response.status === 401 && (await refreshSession())) {
    response = await sendFormData(formData, options);
  }

  if (response.status < 200 || response.status >= 300) {
    let message = `HTTP error! status: ${response.status}`;
    try {
      const error = JSON.parse(response.body);
      message = error.error?.message || error.detail || message;
    } catch {
      // not JSON: keep the status line
    }
    throw new Error(message);
  }

  return JSON.parse(response.body);
}

// Same as uploadFormData, for a multipart endpoint whose errors the caller
// needs structured (a 409 version conflict carries current_version): the
// error is thrown as the JSON body, like api.request does.
async function postFormData<T>(path: string, formData: FormData): Promise<T> {
  const doFetch = () =>
    fetch(`${api.baseUrl}${path}`, {
      method: "POST",
      credentials: "include",
      body: formData,
    });

  let response = await doFetch();
  if (response.status === 401 && (await refreshSession())) {
    response = await doFetch();
  }
  if (!response.ok) {
    const error = await response.json().catch(() => ({
      error: { message: "Unknown error occurred", code: response.status },
    }));
    throw new Error(JSON.stringify(error));
  }
  return response.json();
}

export enum ContractStatus {
  DRAFT = "draft",
  UNDER_REVIEW = "under_review",
  APPROVED = "approved",
  REJECTED = "rejected",
  SIGNED = "signed",
  // Extraction or compliance-check crashed on its own (bad OCR, empty
  // content, agent error) — the pipeline stopped, nobody rejected it.
  PROCESSING_FAILED = "processing_failed",
}

export interface Clause {
  clause_id?: string;
  text?: string;
  content?: string;
  heading?: string;
  level?: number;
  type?: string;
  confidence?: number;
  // Drafted from a template (#30): the mandatory elements and articles the clause rests on.
  elements?: string[] | null;
  articles?: { article_id: string; law_id: string; number: number }[] | null;
}

// Compliance Schema Types
export enum FindingType {
  POLICY_VIOLATION = "policy_violation",
  MISSING_CLAUSE = "missing_clause",
  WEAK_PROVISION = "weak_provision",
  LEGAL_RISK = "legal_risk",
  FINANCIAL_RISK = "financial_risk",
  RED_FLAG = "red_flag",
}

export enum ComplianceDomain {
  POLICY_COMPLIANCE = "policy_compliance",
  FINANCIAL = "financial",
  LEGAL = "legal",
  DATA_PRIVACY = "data_privacy",
  PAYMENT_TERMS = "payment_terms",
  DISPUTE_RESOLUTION = "dispute_resolution",
  INDEMNIFICATION = "indemnification",
  CONFIDENTIALITY = "confidentiality",
}

export enum Severity {
  CRITICAL = "critical",
  HIGH = "high",
  MEDIUM = "medium",
  LOW = "low",
  INFO = "info",
}

export enum ImpactLevel {
  SEVERE = "severe",
  SIGNIFICANT = "significant",
  MODERATE = "moderate",
  MINIMAL = "minimal",
}

export enum AnalysisSource {
  COMPLIANCE_AGENT = "compliance_agent",
  TARIFF_AGENT = "tariff_agent",
  EXTERNAL_REVIEW_AGENT = "external_review_agent",
  ORCHESTRATOR = "orchestrator",
  // Deterministic numeric law limits (FR-LAW-07): no LLM involved.
  RULE_ENGINE = "rule_engine",
  // Per-clause verdicts over the retrieved law (FR-LAW-14).
  LEGAL_REASONING_AGENT = "legal_reasoning_agent",
  // Elements the law requires the contract to contain (FR-LAW-15).
  LAW_CHECKLIST = "law_checklist",
  // A deterministic rule over facts from several law domains (FR-FIELD-07).
  CROSS_DOMAIN_RULE = "cross_domain_rule",
}

// FR-FIELD-07: why a cross-domain rule fired, from the facts it weighed.
export interface CrossDomainMatch {
  rule_id: string;
  score: number;
  threshold: number;
  indicators: { fact: string; clause_id: string | null; source_quote: string | null; weight: number }[];
  article_domains: Record<string, string>;
  review_status: "draft" | "machine_verified" | "reviewed";
}

export type LegalVerdict = "void" | "reducible_by_judge" | "missing_mandatory";

export interface PolicyReference {
  policy_name: string;
  requirement: string;
  section?: string;
  // FR-COMP-08: the cited policy clause, verified against what the check was given.
  policy_clause_id?: string | null;
  policy_clause_title?: string | null;
}

// FR-LAW-06: a law article a finding relies on. Only citations that passed
// the backend's check (article given for the clause, quote in its text) remain.
export interface LawReference {
  article_id: string;
  quote?: string | null;
  // The same passage from the article's official Arabic text (verified).
  quote_ar?: string | null;
}

export interface AffectedClause {
  clause_id: string;
  heading?: string;
  excerpt?: string;
}

export interface RemediationAction {
  action_type: string;
  description: string;
  priority: number;
}

export interface ComplianceFinding {
  finding_id: string;
  finding_type: FindingType;
  domain: ComplianceDomain;
  severity: Severity;
  impact: ImpactLevel;
  confidence_score: number;
  title: string;
  description: string;
  affected_clauses: AffectedClause[];
  policy_violations: PolicyReference[];
  remediation_actions: RemediationAction[];
  business_consequence?: string;
  source: AnalysisSource;
  law_references?: LawReference[];
  // It cited law and none of its citations could be verified.
  uncited?: boolean;
  // FR-COMP-08: false when a policy-scoped finding rests on no policy it was
  // given (nor on law): an AI observation, not a policy breach.
  sourced?: boolean | null;
  // The contract version whose clause edit fixed this finding (FR-WF-05); it
  // stays on record but no longer needs action.
  addressed_in_version?: number | null;
  // From the legal review (FR-LAW-14/15), with the clause rewritten to
  // comply. Applied only through regenerate → diff → confirm (FR-AI-07).
  legal_verdict?: LegalVerdict | null;
  proposed_text?: string | null;
  // Arabic for every law finding (FR-LAW-14); the Arabic wording is for
  // reading, the rewrite keeps the clause's language.
  title_ar?: string | null;
  description_ar?: string | null;
  proposed_text_ar?: string | null;
  // FR-REV-03: the finding's identity across versions (its finding_id is
  // per run). Owner decisions are keyed by it.
  fingerprint?: string;
  // FR-FIELD-03: the law domain(s) whose specialist found it.
  law_domain?: string | null;
  law_domains?: string[];
  // FR-FIELD-07: set only on findings from a cross-domain rule.
  cross_domain?: CrossDomainMatch | null;
}

// FR-AI-07: a proposed clause rewrite, returned by /clauses/{id}/regenerate
// and never saved until the user confirms via updateClause.
export interface ClauseRegenerationResult {
  text: string;
  rationale: string;
  addressed_finding_ids: string[];
}

export interface ComplianceMetrics {
  overall_score: number;
  completeness_score: number;
  total_findings: number;
  critical_count: number;
  high_count: number;
  medium_count: number;
  low_count: number;
  domains_analyzed: ComplianceDomain[];
  missing_critical_clauses: string[];
}

// FR-PIPE-06: per-stage pipeline state, kept separate from the contract's
// business `status` — a stage can be `stale` after an edit even when the
// business status hasn't changed.
export type StageStatusValue = "pending" | "running" | "done" | "failed" | "stale";

export interface StageState {
  status: StageStatusValue;
  error: string | null;
  updated_at: string;
  policy_ids?: string[] | null;
}

// FR-SIGN-01: only present once the contract is `signed`; immutable once set.
export interface ContractSignature {
  image_key: string;
  signer_id: string;
  signer_name: string;
  signed_at: string;
}

export interface ContractDocument {
  _id: string;
  file_name: string;
  file_id: string;
  created_by?: string;
  category?: string;
  signature?: ContractSignature | null;
  content?: string;
  status: ContractStatus;
  created_at: string;
  uploaded_at: string;
  version: number;
  last_updated: string;
  clauses?: Clause[];
  risks?: ComplianceFinding[];
  compliance_score?: number | null;
  // Formula that computed compliance_score from the findings. Missing on
  // scores the AI agents reported themselves, which aren't comparable.
  compliance_score_version?: number | null;
  // How the clauses were found and the share of the document they hold.
  // Missing on contracts extracted before this was recorded.
  extraction_method?: "numbering" | "anchors" | null;
  extraction_coverage?: number | null;
  findings?: ComplianceFinding[];
  metrics?: ComplianceMetrics;
  executive_summary?: string;
  recommendation?: string;
  law_check?: LawCheck | null;
  // The policy part of the last check (#46, FR-COMP-08/09).
  policy_check?: {
    selected: number;
    citations_removed: number;
    citation_checks?: Record<string, number>;
    coverage_gaps?: string[];
  } | null;
  // FR-COMP-09: which laws the contract touches, read at extraction.
  jurisdictions?: JurisdictionsRecord | null;
  routing_plan?: RoutingPlan | null;
  law_domains?: Record<string, LawDomainRun> | null;
  law_report?: LawReport | null;
  // "drafted": written from a law template (#30), which then also repairs it.
  source?: string | null;
  template?: { template_id: string; version: number } | null;
  extraction: StageState;
  compliance: StageState;
  // Present only while clause extraction or the compliance check is still
  // running for this contract — the detail page renders a live processing
  // screen off this instead of details that don't fully exist yet.
  active_job?: {
    job_id: string;
    job_type: "extract_clauses" | "compliance_check";
    status: "pending" | "running" | "completed" | "failed";
    progress: number;
    stage_message: string | null;
    result: unknown;
    error: string | null;
  } | null;
}

// FR-COMP-09: one verified fact about the contract's jurisdictions.
export interface JurisdictionFact<T> {
  value: T | null;
  status: "found" | "absent" | "unclear";
  clause_id?: string | null;
  source_quote?: string | null;
  note?: string | null;
}

export type JurisdictionField = "governing_law" | "parties" | "place_of_performance" | "forum";

export interface JurisdictionsRecord {
  status: "done" | "failed";
  error?: string;
  stale?: boolean;
  user_set?: JurisdictionField[];
  values?: {
    governing_law?: JurisdictionFact<string>;
    parties?: JurisdictionFact<{ name: string; country: string | null }[]>;
    place_of_performance?: JurisdictionFact<string>;
    forum?: JurisdictionFact<{ type: "court" | "arbitration"; seat: string | null; country: string | null }>;
  };
}

// FR-LAW-05..07: the law part of the last compliance check.
export interface LawCheck {
  jurisdiction: string | null;
  // FR-LAW-09/16: covered | partial (overriding articles only) | not_covered
  // | assumed (governing law unknown, checked against the default).
  coverage?: "covered" | "partial" | "not_covered" | "assumed" | null;
  not_covered_law?: string | null;
  coverage_reason?: string | null;
  articles?: number;
  skipped: string | null;
  failed: boolean;
  rule_findings: number;
  // Absent on a template-only check (a drafted or demo contract, #10): no
  // AI ran, so there were no citations or retrieved articles to count.
  citations?: {
    checked: number;
    kept: number;
    dropped: number;
    dropped_details: { finding_id: string; article_id: string; reason: string }[];
    uncited: string[];
  };
  used?: { article_id: string; role: string; clause_ids: string[]; replaced: string | null }[];
  reasoning?: LegalReasoningReport;
  checklist?: LawChecklistReport;
  // FR-LAW-07 (#10): the mandatory elements of this kind of contract, checked in code.
  template_checklist?: MandatoryChecklist;
}

export interface MandatoryChecklistItem {
  element_id: string;
  label: string;
  status: "present" | "missing" | "vague";
  severity: string;
  clause_id: string | null;
  excerpt: string | null;
  article_id: string;
  quote: string | null;
}

export interface MandatoryChecklist {
  template_id: string;
  title: string;
  law_domain: string;
  items: MandatoryChecklistItem[];
  present: number;
  total: number;
}

// FR-LAW-14: the per-clause legal review of the last check.
export interface LegalReasoningReport {
  status: "done" | "partial" | "failed" | "skipped";
  reason?: string;
  error?: string;
  batches?: number;
  clauses?: number;
  verdicts?: Record<"ok" | "deviation_allowed" | LegalVerdict, number>;
  suppletive_downgraded?: number;
  dropped?: { clause_id: string; article_id: string; reason: string }[];
  unanswered?: string[];
  not_checked?: string[];
  errors?: string[];
}

// FR-LAW-15: the mandatory-elements checklist of the last check.
export interface LawChecklistReport {
  status: "done" | "partial" | "failed" | "skipped";
  reason?: string;
  error?: string;
  elements?: {
    key: string;
    element: string;
    element_ar?: string | null;
    article_id: string;
    status: "present" | "absent" | "not_applicable" | "unanswered" | "not_checked";
    clause_id?: string | null;
  }[];
  dropped?: { key: string; reason: string }[];
}

// FR-LAW-08: GET /contract/{id}/law — the graph slice the check used.
export interface LawSliceArticle {
  article_id: string;
  law_id: string;
  number: number | null;
  // "41 bis" for an article an amending law inserted; else the number.
  label?: string | null;
  // The amending law whose wording the text is (e.g. "DZ-LOI-25-11").
  wording_of?: string | null;
  text_fr: string | null;
  text_ar: string | null;
  source_url_fr: string | null;
  source_url_ar: string | null;
  review_status: "draft" | "machine_verified" | "reviewed" | null;
  in_force: boolean | null;
  needs_review_ar: string[] | null;
  // Which version prevails, when the French and Arabic texts disagree.
  reading_note?: string | null;
  law_label: string | null;
  law_title: string | null;
  jo_ref: string | null;
  signature_date: string | null;
  consolidated: boolean | null;
  amended_by: string[];
  repealed: boolean;
  role: "retrieved" | "referenced" | "cited" | "checklist";
  nature?: "imperative" | "suppletive" | null;
  clause_ids: string[];
  replaced: string | null;
}

export interface LawSliceEdge {
  from: string;
  to: string;
  type: "REFERS_TO" | "AMENDED_BY";
}

export interface LawSliceFinding {
  finding_id: string;
  title: string;
  severity: Severity;
  source: AnalysisSource;
  uncited: boolean;
  clause_ids: string[];
  cites: string[];
}

export interface ContractLawSlice {
  checked: boolean;
  law_check: LawCheck | null;
  articles: LawSliceArticle[];
  edges: LawSliceEdge[];
  findings: LawSliceFinding[];
}

// FR-PIPE-06: the one consolidated treatment state — the UI reads this
// instead of inferring "treated" from null clauses/risks.
export type TreatmentAction =
  | "extract_clauses"
  | "compliance_check"
  | "retry_extraction"
  | "retry_compliance"
  | null;

export interface TreatmentStatus {
  extraction: StageState;
  compliance: StageState;
  treated: boolean;
  next_action: TreatmentAction;
  // FR-FIELD-05 (#50): one status per law domain of the last check.
  law_domains?: Record<string, LawDomainStatus>;
  active_job: ContractDocument["active_job"];
}

// FR-AI-08: the Copilot and clause list must only show findings the
// backend actually produced for this clause — never an invented score.
export function findingsForClause(
  findings: ComplianceFinding[] | undefined,
  clauseId: string | undefined
): ComplianceFinding[] {
  if (!findings || !clauseId) return [];
  return findings.filter((f) =>
    f.affected_clauses.some((a) => a.clause_id === clauseId)
  );
}

export interface ContractsListParams {
  status?: ContractStatus;
  skip?: number;
  limit?: number;
  sort_by?: string;
  sort_order?: "asc" | "desc";
}

export interface DashboardStats {
  totalContracts: number;
  pendingContracts: number;
  completedContracts: number;
  discardedContracts: number;
  untreatedContracts: number;
}

export interface DiffSummary {
  lines_added: number;
  lines_removed: number;
  changed: boolean;
}

// FR-AUD-02 (#47): one real, backend-computed entry per save — content
// hash, real author, real diff. Never generate this shape client-side.
export interface ContractVersionEntry {
  id: string;
  version: number;
  content_hash: string;
  author_id: string;
  diff_summary: DiffSummary;
  changed_fields: string[];
  created_at: string;
  // FR-REV-01: "upload" when this version was uploaded as a new review
  // round; file_name is its file (null for pasted text) and
  // previous_file_name the one it replaced.
  source: string | null;
  file_name: string | null;
  previous_file_name: string | null;
  has_file: boolean;
}

export interface NewVersionResult {
  job_id: string;
  version: number;
}

export const contractActions = {
  // FR-COMP-09: an editor corrects one jurisdiction field; extraction never
  // overwrites it afterwards.
  updateJurisdiction(contractId: string, field: JurisdictionField, value: unknown): Promise<JurisdictionsRecord> {
    return api.patch<JurisdictionsRecord>(`/contract/${contractId}/jurisdictions`, { field, value });
  },

  // Get list of contracts
  async listContracts(
    params?: ContractsListParams
  ): Promise<ContractDocument[]> {
    const queryParams = new URLSearchParams();
    if (params?.status) queryParams.append("status", params.status);
    if (params?.skip) queryParams.append("skip", params.skip.toString());
    if (params?.limit) queryParams.append("limit", params.limit.toString());
    if (params?.sort_by) queryParams.append("sort_by", params.sort_by);
    if (params?.sort_order) queryParams.append("sort_order", params.sort_order);

    const queryString = queryParams.toString();
    return api.get<ContractDocument[]>(
      `/contract${queryString ? `?${queryString}` : ""}`
    );
  },

  // Get a single contract by ID
  async getContract(id: string): Promise<ContractDocument> {
    return api.get<ContractDocument>(`/contract/${id}`);
  },

  // FR-LAW-08: the law the last compliance check used.
  async getContractLaw(id: string): Promise<ContractLawSlice> {
    return api.get<ContractLawSlice>(`/contract/${id}/law`);
  },

  // FR-PIPE-06: the one consolidated treatment state.
  async getTreatmentStatus(id: string): Promise<TreatmentStatus> {
    return api.get<TreatmentStatus>(`/contract/${id}/treatment-status`);
  },

  // FR-AUD-02: real per-version history, newest first.
  async getVersions(
    id: string,
    skip = 0,
    limit = 50
  ): Promise<ContractVersionEntry[]> {
    return api.get<ContractVersionEntry[]>(
      `/contract/${id}/versions?skip=${skip}&limit=${limit}`
    );
  },

  // FR-REV-01: the counterparty's next version, as a file or pasted text.
  // Extraction is queued server-side; the page's active-job screen takes
  // over from there.
  async uploadNewVersion(
    id: string,
    input: { file?: File; content?: string; expectedVersion: number }
  ): Promise<NewVersionResult> {
    const formData = new FormData();
    if (input.file) formData.append("file", input.file);
    if (input.content) formData.append("content", input.content);
    formData.append("expected_version", String(input.expectedVersion));
    return postFormData<NewVersionResult>(`/contract/${id}/versions`, formData);
  },

  // The original file of one version (GET /contract/{id}/versions/{n}/file).
  async getVersionFile(id: string, version: number): Promise<Blob> {
    return api.getBlob(`/contract/${id}/versions/${version}/file`);
  },

  // URL of the original uploaded/scanned file (see GET /contract/{id}/file)
  // — not every contract has one (hand-written drafts never had a real
  // file), so callers should be ready for it to 404.
  getFileUrl(id: string): string {
    return `${api.baseUrl}/contract/${id}/file`;
  },

  // Upload a new contract
  async uploadContract(
    formData: FormData,
    name?: string,
    category?: string,
    options?: UploadOptions
  ): Promise<ContractDocument> {
    // Add name and category to form data if provided
    if (name) {
      formData.append("name", name);
    }
    if (category) {
      formData.append("category", category);
    }

    return uploadFormData(formData, options);
  },

  // Upload contract content (text written by hand)
  async uploadContractContent(
    content: string,
    fileName: string,
    category?: string
  ): Promise<ContractDocument> {
    const formData = new FormData();
    formData.append("content", content);
    formData.append("name", fileName);
    if (category) {
      formData.append("category", category);
    }

    return uploadFormData(formData);
  },

  // Update contract status
  async updateContractStatus(
    id: string,
    status: ContractStatus,
    expected_version?: number,
    signature_image?: string
  ): Promise<ContractDocument> {
    return api.put<ContractDocument>(`/contract/${id}/status`, {
      new_status: status,
      expected_version,
      signature_image,
    });
  },

  // FR-SIGN-02: a real, paginated PDF — the signature block is included
  // automatically server-side once the contract is signed.
  async exportPdf(id: string): Promise<Blob> {
    return api.getBlob(`/contract/${id}/export.pdf`);
  },

  // Update contract (content, name, and/or category)
  async updateContract(
    id: string,
    data: {
      content?: string;
      name?: string;
      category?: string;
      expected_version?: number;
    }
  ): Promise<ContractDocument> {
    await api.put<ContractDocument>(`/contract/${id}`, data);
    await this.extractClauses(id);
    await this.complianceCheck(id);
    return this.getContract(id);
  },

  // FR-AI-07: proposes a rewrite for one clause. Saves nothing — the
  // caller confirms via updateClause below.
  async regenerateClause(
    contractId: string,
    clauseId: string
  ): Promise<ClauseRegenerationResult> {
    return api.post<ClauseRegenerationResult>(
      `/contract/${contractId}/clauses/${clauseId}/regenerate`
    );
  },

  // Persists a confirmed clause rewrite (or a manual edit). Marks
  // compliance stale server-side; does not re-run it automatically.
  async updateClause(
    contractId: string,
    clauseId: string,
    data: { text: string; heading?: string; expected_version?: number }
  ): Promise<ContractDocument> {
    return api.patch<ContractDocument>(
      `/contract/${contractId}/clauses/${clauseId}`,
      data
    );
  },

  // Delete a contract
  async deleteContract(id: string): Promise<{ message: string }> {
    return api.delete<{ message: string }>(`/contract/${id}`);
  },

  // FR-PIPE-07: enqueues extraction and returns immediately — the caller
  // (the detail page's Run-treatment banner) invalidates the contract
  // query and lets the existing active_job mechanism take over the live
  // progress screen, rather than this method streaming it itself.
  async startExtraction(id: string): Promise<{ job_id: string }> {
    return api.post<{ job_id: string }>(`/contract/${id}/extract-clauses`);
  },

  // Same as startExtraction, for the compliance stage.
  async startComplianceCheck(id: string, policyIds?: string[]): Promise<{ job_id: string }> {
    return api.post<{ job_id: string }>(`/contract/${id}/compliance-check`, {
      policy_ids: policyIds,
    });
  },

  // Extract clauses from a contract — enqueues a background job and drives
  // it to completion (see extract_clauses_endpoint in backend/app/api/contract.py).
  async extractClauses(
    id: string,
    onUpdate?: (update: JobUpdate<{ clauses: Clause[] }>) => void
  ): Promise<{ clauses: Clause[] }> {
    return jobsActions.runJob(`/contract/${id}/extract-clauses`, onUpdate);
  },

  // Run compliance check on a contract — same enqueue-and-drive-to-completion
  // pattern as extractClauses (see compliance_check_endpoint), optionally
  // scoped to a set of saved policies.
  async complianceCheck(
    id: string,
    onUpdate?: (
      update: JobUpdate<{
        status: string;
        compliance_score: number;
        findings: ComplianceFinding[];
        metrics: ComplianceMetrics;
        executive_summary: string;
        recommendation: string;
        required_actions: string[];
      }>
    ) => void,
    policyIds?: string[]
  ): Promise<{
    status: string;
    compliance_score: number;
    findings: ComplianceFinding[];
    metrics: ComplianceMetrics;
    executive_summary: string;
    recommendation: string;
    required_actions: string[];
  }> {
    return jobsActions.runJob(
      `/contract/${id}/compliance-check`,
      onUpdate,
      undefined,
      { policy_ids: policyIds && policyIds.length > 0 ? policyIds : null }
    );
  },

  // Re-enqueues whichever stage crashed for a contract stuck in
  // PROCESSING_FAILED (see retry_processing_endpoint). Just kicks off the
  // job — the caller should refetch the contract afterwards so its
  // active_job (and the live processing screen) picks it up.
  async retryProcessing(id: string): Promise<{ job_id: string }> {
    return api.post(`/contract/${id}/retry`);
  },

  // FR-FIELD-05: re-runs one law domain of the last check.
  async retryLawDomain(id: string, domain: string): Promise<{ job_id: string }> {
    return api.post(`/contract/${id}/retry?domain=${encodeURIComponent(domain)}`);
  },

  // FR-FIELD-06: writes the law report's summary again.
  async retryLawSummary(id: string): Promise<{ job_id: string }> {
    return api.post(`/contract/${id}/law-report/summary`);
  },

  // Get dashboard statistics
  async getDashboardStats(): Promise<DashboardStats> {
    const contracts = await this.listContracts({ limit: 1000 });

    const totalContracts = contracts.length;
    const pendingContracts = contracts.filter(
      (c) =>
        c.status === ContractStatus.UNDER_REVIEW ||
        c.status === ContractStatus.DRAFT
    ).length;
    const completedContracts = contracts.filter(
      (c) =>
        c.status === ContractStatus.APPROVED ||
        c.status === ContractStatus.SIGNED
    ).length;
    const discardedContracts = contracts.filter(
      (c) => c.status === ContractStatus.REJECTED
    ).length;
    // FR-PIPE-08: derived from the real per-stage state, not a null check
    // (kept inline — lib/contract-status.ts's isTreated already imports
    // ContractDocument from this file, so importing back would cycle).
    const untreatedContracts = contracts.filter(
      (c) => !(c.extraction?.status === "done" && c.compliance?.status === "done")
    ).length;

    return {
      totalContracts,
      pendingContracts,
      completedContracts,
      discardedContracts,
      untreatedContracts,
    };
  },
};

// FR-FIELD-02 (#49): which law domains each clause was sent to, and why.
export interface RoutedDomain {
  domain: string;
  confidence: number;
  reason: "base" | "reference" | "keyword" | "category" | "llm";
}

export interface RoutingPlan {
  status: "done" | "failed";
  clauses?: Record<string, RoutedDomain[]>;
  unrouted_clauses?: string[];
  low_confidence_clauses?: string[];
  model?: string;
  duration_s?: number;
  min_confidence?: number;
  stale?: boolean;
  routed_at?: string;
  error?: string;
}

export type LawDomainStatus = "pending" | "running" | "done" | "failed" | "stale" | "not_covered";

// FR-FIELD-05 (#50): each law domain's run in the last check.
export interface LawDomainRun {
  status: LawDomainStatus;
  clause_ids: string[];
  articles: number;
  skipped?: string | null;
  findings: number;
  reasoning?: string | null;
  checklist?: string | null;
  error?: string | null;
  duration_s?: number;
  stale?: boolean;
  finished_at?: string;
}

// FR-FIELD-06 (#51): the law review aggregated across domains. One result
// per domain, never an averaged legal score.
export type DomainCoverage = "covered" | "partial" | "not_covered" | "failed" | "stale";

export interface LawDomainResult {
  coverage: DomainCoverage;
  coverage_reason: string | null;
  clauses: number;
  articles: number;
  findings: number;
  by_verdict: Record<string, number>;
  by_severity: Record<string, number>;
  clean: boolean | null; // null when the domain was not (fully) checked
}

export interface LawConflictSide {
  finding_id: string | null;
  domains: string[];
  verdict: string;
  severity: string | null;
  article_ids: string[];
  imperative: boolean;
}

export interface LawConflict {
  clause_id: string;
  domains: string[];
  verdicts: LawConflictSide[];
  resolution: { kept: string | null; verdict: string; rule: "imperative_over_suppletive" | "higher_severity" };
}

export interface LawReport {
  version: number;
  domains: Record<string, LawDomainResult>;
  // Merged across domains: a finding found by several lists them all.
  findings: (ComplianceFinding & { merged_from?: string[] })[];
  conflicts: LawConflict[];
  coverage: "covered" | "partial" | "not_covered" | "failed";
  summary: string | null;
  summary_error: string | null;
  stale?: boolean;
  aggregated_at: string;
  // FR-FIELD-07: risks found by rules across domains, kept out of arbitration.
  cross_domain_risks?: ComplianceFinding[];
}

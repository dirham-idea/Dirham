import { api } from "./api";

export enum PolicyStatus {
  DRAFT = "draft",
  ACTIVE = "active",
  ARCHIVED = "archived",
  DELETED = "deleted",
}

export interface Clause {
  clause_id: string;
  title: string;
  text: string;
  numeric_limits?: Record<string, number>;
  mandatory: boolean;
  // FR-POL-07: set on clauses drafted from an official page.
  source_excerpt?: string | null;
  article_ref?: string | null;
  source_url?: string | null;
  retrieved_at?: string | null;
}

export interface Policy {
  id: string;
  name: string;
  country: string;
  policy_type: string;
  description?: string;
  version: number;
  clauses: Clause[];
  created_by: string;
  created_at: string;
  updated_at: string;
  status: PolicyStatus;
  source_policy_id?: string | null;
  // Whether the last save reached the policy index. "failed": a compliance
  // check refuses the policy until it is saved again. Missing on older policies.
  index_status?: "indexed" | "failed" | null;
  index_error?: string | null;
}

export interface PolicyCreate {
  name: string;
  country: string;
  policy_type: string;
  description?: string;
  clauses?: Clause[];
  status?: PolicyStatus;
}

export interface PolicyUpdate {
  name?: string;
  description?: string;
  clauses?: Clause[];
  status?: PolicyStatus;
}

export interface PoliciesListParams {
  country?: string;
  policy_type?: string;
  q?: string;
  status?: PolicyStatus;
  // Scopes to "my library" — omit entirely for the global discovery browse.
  created_by?: string;
  // The shared library: mine, my teammates' and the starter policies.
  library?: boolean;
}

export interface PolicyFacets {
  countries: string[];
  policy_types: string[];
}

export interface PolicyImport {
  source_policy_id: string;
  custom_name: string;
}

// A web-discovered policy, shaped as a bulk-create body plus the source it
// was drafted from — the dialog shows source_url/source_title so a
// reviewer can verify the claim before adding it (FR-POL-05).
export interface DiscoveredPolicy {
  name: string;
  description?: string;
  country: string;
  policy_type: string;
  source_url: string;
  source_title: string;
  clauses: DiscoveredClause[];
  // Set on a policy an earlier search found (GET /templates/discover/recent).
  searched_at?: string;
}

export interface DiscoveredClause {
  title: string;
  text: string;
  source_excerpt: string; // verified word for word on source_url
  article_ref?: string | null;
  source_url: string;
  retrieved_at?: string | null;
}

export interface DiscoverPoliciesResult {
  candidates: DiscoveredPolicy[];
  sources: { url: string; title: string }[];
  // FR-POL-06: set when no allowlisted official page was found or read.
  no_official_source?: boolean;
  reason?: string;
}

export interface BulkCreateResult {
  created: Policy[];
  skipped: string[];
}

export const policyActions = {
  // Get list of policies (templates)
  async listPolicies(params?: PoliciesListParams): Promise<Policy[]> {
    const queryParams = new URLSearchParams();
    if (params?.country) queryParams.append("country", params.country);
    if (params?.policy_type)
      queryParams.append("policy_type", params.policy_type);
    if (params?.q) queryParams.append("q", params.q);
    if (params?.status) queryParams.append("status", params.status);
    if (params?.created_by) queryParams.append("created_by", params.created_by);
    if (params?.library) queryParams.append("library", "true");

    const queryString = queryParams.toString();
    return api.get<Policy[]>(
      `/templates${queryString ? `?${queryString}` : ""}`
    );
  },

  // Get the distinct countries/policy types currently in use, for dynamic pickers
  async getFacets(): Promise<PolicyFacets> {
    return api.get<PolicyFacets>("/templates/facets");
  },

  // Every country and field a policy can target (the full catalog merged with
  // the values already in use), for pickers that must offer more than what exists.
  async getCatalog(): Promise<PolicyFacets> {
    return api.get<PolicyFacets>("/templates/catalog");
  },

  // Clone an existing policy under a custom name into the current user's library
  async importPolicy(data: PolicyImport): Promise<Policy> {
    return api.post<Policy>("/templates/import", data);
  },

  // Get a single policy by ID
  async getPolicy(id: string): Promise<Policy> {
    return api.get<Policy>(`/templates/${id}`);
  },

  // Create a new policy
  async createPolicy(data: PolicyCreate): Promise<Policy> {
    return api.post<Policy>("/templates", data);
  },

  // Update a policy
  async updatePolicy(id: string, data: PolicyUpdate): Promise<Policy> {
    return api.request<Policy>(`/templates/${id}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    });
  },

  // Policies earlier searches by me or my teammates found, newest first.
  async recentDiscoveries(): Promise<{ candidates: DiscoveredPolicy[] }> {
    return api.get<{ candidates: DiscoveredPolicy[] }>("/templates/discover/recent");
  },

  // Delete a policy
  async deletePolicy(id: string): Promise<{ detail: string }> {
    return api.delete<{ detail: string }>(`/templates/${id}`);
  },

  // Add one or more (already-drafted) policies to the caller's library in
  // one step. Always lands as draft server-side (PRD N-3: review before use).
  async bulkCreatePolicies(
    policies: DiscoveredPolicy[]
  ): Promise<BulkCreateResult> {
    return api.post<BulkCreateResult>("/templates/bulk", { policies });
  },
};

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { extractErrorMessage } from "../api";
import {
  policyActions,
  type PolicyCreate,
  type PolicyUpdate,
  type PoliciesListParams,
  type PolicyImport,
  type DiscoveredPolicy,
} from "../policies";

// Query keys
export const policyKeys = {
  all: ["policies"] as const,
  lists: () => [...policyKeys.all, "list"] as const,
  list: (params?: PoliciesListParams) =>
    [...policyKeys.lists(), params] as const,
  details: () => [...policyKeys.all, "detail"] as const,
  detail: (id: string) => [...policyKeys.details(), id] as const,
  facets: () => [...policyKeys.all, "facets"] as const,
  catalog: () => [...policyKeys.all, "catalog"] as const,
  recent: () => [...policyKeys.all, "recent-discoveries"] as const,
};

// Policies earlier searches found, kept until someone adds them.
export function useRecentDiscoveries(options?: { enabled?: boolean }) {
  return useQuery({
    queryKey: policyKeys.recent(),
    queryFn: () => policyActions.recentDiscoveries(),
    enabled: options?.enabled,
  });
}

// Hook to get list of policies. Pass `enabled: false` while a required
// scoping value (e.g. the current user's email for a "my library" view)
// isn't available yet, so it fails closed instead of briefly querying
// unscoped.
export function usePolicies(
  params?: PoliciesListParams,
  options?: { enabled?: boolean }
) {
  return useQuery({
    queryKey: policyKeys.list(params),
    queryFn: () => policyActions.listPolicies(params),
    enabled: options?.enabled,
  });
}

// Hook to get a single policy
export function usePolicy(id: string) {
  return useQuery({
    queryKey: policyKeys.detail(id),
    queryFn: () => policyActions.getPolicy(id),
    enabled: !!id,
  });
}

// Hook to create a policy
export function useCreatePolicy() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: PolicyCreate) => policyActions.createPolicy(data),
    onSuccess: () => {
      // Invalidate and refetch policies list
      queryClient.invalidateQueries({ queryKey: policyKeys.lists() });
    },
    onError: (error) => {
      toast.error(extractErrorMessage(error) || "Failed to create policy");
    },
  });
}

// Hook to update a policy
export function useUpdatePolicy() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: PolicyUpdate }) =>
      policyActions.updatePolicy(id, data),
    onSuccess: (data) => {
      // Invalidate the specific policy and list
      queryClient.invalidateQueries({ queryKey: policyKeys.detail(data.id) });
      queryClient.invalidateQueries({ queryKey: policyKeys.lists() });
    },
    onError: (error) => {
      toast.error(extractErrorMessage(error) || "Failed to update policy");
    },
  });
}

// Hook to delete a policy
export function useDeletePolicy() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => policyActions.deletePolicy(id),
    onSuccess: () => {
      // Invalidate all policy queries
      queryClient.invalidateQueries({ queryKey: policyKeys.all });
    },
    onError: (error) => {
      toast.error(extractErrorMessage(error) || "Failed to delete policy");
    },
  });
}

// Hook to get the distinct countries/policy types currently in use
export function usePolicyFacets() {
  return useQuery({
    queryKey: policyKeys.facets(),
    queryFn: () => policyActions.getFacets(),
  });
}

// Hook to get every country and field a policy can target, not only those in use
export function usePolicyCatalog() {
  return useQuery({
    queryKey: policyKeys.catalog(),
    queryFn: () => policyActions.getCatalog(),
    staleTime: 60 * 60_000,
    // Algeria first: it is the jurisdiction every check runs against.
    select: (catalog) => ({
      ...catalog,
      countries: [...catalog.countries].sort((a, b) => Number(b === "Algeria") - Number(a === "Algeria")),
    }),
  });
}

// Hook to import (clone) a policy under a custom name
export function useImportPolicy() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: PolicyImport) => policyActions.importPolicy(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: policyKeys.lists() });
      queryClient.invalidateQueries({ queryKey: policyKeys.facets() });
    },
    onError: (error) => {
      toast.error(extractErrorMessage(error) || "Failed to save policy");
    },
  });
}

// Hook to add web-discovered policy candidates to the library in one step
export function useBulkCreatePolicies() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (policies: DiscoveredPolicy[]) =>
      policyActions.bulkCreatePolicies(policies),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: policyKeys.lists() });
      queryClient.invalidateQueries({ queryKey: policyKeys.facets() });
    },
    onError: (error) => {
      toast.error(extractErrorMessage(error) || "Failed to add policies");
    },
  });
}

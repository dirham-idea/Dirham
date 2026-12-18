import {
  useQuery,
  useMutation,
  useQueryClient,
  useInfiniteQuery,
  type QueryClient,
} from "@tanstack/react-query";
import { toast } from "sonner";
import { extractErrorMessage, getVersionConflict } from "../api";
import { analyzeContracts } from "@/lib/contract-analytics";
import {
  contractActions,
  type ContractStatus,
  type ContractsListParams,
} from "../contracts";

// Query keys
export const contractKeys = {
  all: ["contracts"] as const,
  lists: () => [...contractKeys.all, "list"] as const,
  list: (params?: ContractsListParams) =>
    [...contractKeys.lists(), params] as const,
  details: () => [...contractKeys.all, "detail"] as const,
  detail: (id: string) => [...contractKeys.details(), id] as const,
  stats: () => [...contractKeys.all, "stats"] as const,
  versions: (id: string) => [...contractKeys.detail(id), "versions"] as const,
  law: (id: string) => [...contractKeys.detail(id), "law"] as const,
};

// Hook to get list of contracts
export function useContracts(params?: ContractsListParams) {
  return useQuery({
    queryKey: contractKeys.list(params),
    queryFn: () => contractActions.listContracts(params),
  });
}

// Hook to get contracts with infinite scroll
export function useInfiniteContracts(
  params?: Omit<ContractsListParams, "skip">
) {
  const LIMIT = 20;

  return useInfiniteQuery({
    queryKey: [...contractKeys.lists(), "infinite", params],
    queryFn: ({ pageParam = 0 }) =>
      contractActions.listContracts({
        ...params,
        skip: pageParam,
        limit: LIMIT,
        sort_by: "created_at",
        sort_order: "desc",
      }),
    initialPageParam: 0,
    getNextPageParam: (lastPage, allPages) => {
      return lastPage.length === LIMIT ? allPages.length * LIMIT : undefined;
    },
  });
}

// Hook to get a single contract
export function useContract(id: string) {
  return useQuery({
    queryKey: contractKeys.detail(id),
    queryFn: () => contractActions.getContract(id),
    enabled: !!id,
  });
}

// The contract page reads its contract under ["contract", id], the shared
// hooks under contractKeys.detail(id) (with treatment status and the law
// slice below it). A change to a contract refreshes both, or the page keeps
// showing the state from before the change.
export function invalidateContract(queryClient: QueryClient, id: string) {
  queryClient.invalidateQueries({ queryKey: ["contract", id] });
  queryClient.invalidateQueries({ queryKey: contractKeys.detail(id) });
}

// Hook to get the law slice the last compliance check used (FR-LAW-08)
export function useContractLaw(id: string, enabled = true) {
  return useQuery({
    queryKey: contractKeys.law(id),
    queryFn: () => contractActions.getContractLaw(id),
    enabled: !!id && enabled,
    // The backend already retries the graph once; show "graph down" quickly.
    retry: 1,
  });
}

// Hook to get a contract's real version history (FR-AUD-02, #47)
export function useContractVersions(id: string) {
  return useQuery({
    queryKey: contractKeys.versions(id),
    queryFn: () => contractActions.getVersions(id),
    enabled: !!id,
  });
}

// Hook to get everything the dashboard charts, from one list fetch. Same
// 1000-contract window as getDashboardStats.
export function useContractAnalytics(options?: { refetchInterval?: number | false }) {
  return useQuery({
    refetchInterval: options?.refetchInterval,
    // Under the stats key, so every mutation that refreshes the figures refreshes the charts too.
    queryKey: contractKeys.stats(),
    queryFn: async () => analyzeContracts(await contractActions.listContracts({ limit: 1000 })),
  });
}

// Hook to upload a contract
export function useUploadContract() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (formData: FormData) =>
      contractActions.uploadContract(formData),
    onSuccess: () => {
      // Invalidate and refetch contracts list and stats
      queryClient.invalidateQueries({ queryKey: contractKeys.lists() });
      queryClient.invalidateQueries({ queryKey: contractKeys.stats() });
    },
    onError: (error) => {
      toast.error(extractErrorMessage(error) || "Failed to upload contract");
    },
  });
}

// FR-REV-01: upload a new version into the same contract. Conflicts and
// other errors are left to the caller, which shows them inline.
export function useUploadNewVersion(id: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (input: { file?: File; content?: string; expectedVersion: number }) =>
      contractActions.uploadNewVersion(id, input),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: contractKeys.detail(id) });
      queryClient.invalidateQueries({ queryKey: ["contract", id] });
      queryClient.invalidateQueries({ queryKey: contractKeys.lists() });
    },
  });
}

// Hook to update contract status
export function useUpdateContractStatus() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      id,
      status,
      expected_version,
      signature_image,
    }: {
      id: string;
      status: ContractStatus;
      expected_version?: number;
      signature_image?: string;
    }) => contractActions.updateContractStatus(id, status, expected_version, signature_image),
    onSuccess: (data) => {
      // Invalidate the specific contract and related queries
      queryClient.invalidateQueries({
        queryKey: contractKeys.detail(data._id),
      });
      queryClient.invalidateQueries({ queryKey: contractKeys.lists() });
      queryClient.invalidateQueries({ queryKey: contractKeys.stats() });
    },
    onError: (error) => {
      if (getVersionConflict(error)) return;
      toast.error(
        extractErrorMessage(error) || "Failed to update contract status"
      );
    },
  });
}

// FR-PIPE-06: the consolidated treatment state driving the Run-treatment
// banner. Polled while a job could plausibly be active, since SSE alone
// (see contracts.$id.tsx's job stream) doesn't cover the moment right
// after a job is enqueued but before the page has picked up active_job.
export function useTreatmentStatus(id: string, options?: { refetchInterval?: number | false }) {
  return useQuery({
    queryKey: [...contractKeys.detail(id), "treatment-status"],
    queryFn: () => contractActions.getTreatmentStatus(id),
    enabled: !!id,
    refetchInterval: options?.refetchInterval,
  });
}

// Hook to delete a contract
export function useDeleteContract() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => contractActions.deleteContract(id),
    onSuccess: () => {
      // Invalidate all contract queries
      queryClient.invalidateQueries({ queryKey: contractKeys.all });
    },
    onError: (error) => {
      toast.error(extractErrorMessage(error) || "Failed to delete contract");
    },
  });
}

// Hook to extract clauses
export function useExtractClauses() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => contractActions.extractClauses(id),
    onSuccess: (_, id) => {
      // Invalidate the specific contract to refetch with clauses
      queryClient.invalidateQueries({ queryKey: contractKeys.detail(id) });
    },
    onError: (error) => {
      toast.error(extractErrorMessage(error) || "Failed to extract clauses");
    },
  });
}

// Hook to run compliance check
export function useComplianceCheck() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => contractActions.complianceCheck(id),
    onSuccess: (_, id) => {
      // Invalidate the specific contract to refetch with compliance data
      queryClient.invalidateQueries({ queryKey: contractKeys.detail(id) });
    },
    onError: (error) => {
      toast.error(
        extractErrorMessage(error) || "Failed to run compliance check"
      );
    },
  });
}

// Hook to update contract (content, name, and/or category)
export function useUpdateContract() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      id,
      data,
    }: {
      id: string;
      data: {
        content?: string;
        name?: string;
        category?: string;
        expected_version?: number;
      };
    }) => contractActions.updateContract(id, data),
    onSuccess: (_, { id }) => {
      // Invalidate the specific contract (which includes clauses data)
      queryClient.invalidateQueries({
        queryKey: contractKeys.detail(id),
      });
      // Invalidate contract lists
      queryClient.invalidateQueries({
        queryKey: contractKeys.lists(),
      });
      // Invalidate stats
      queryClient.invalidateQueries({
        queryKey: contractKeys.stats(),
      });
      // Invalidate all queries containing this contract's id to ensure fresh clause data
      queryClient.invalidateQueries({
        predicate: (query) => {
          return query.queryKey.some(
            (key) => typeof key === "string" && key === id
          );
        },
      });
    },
    onError: (error) => {
      // A stale-version conflict gets its own banner with a reload action
      // in the Edit tab (see contracts.$id.tsx) — a generic toast here
      // would be redundant and less actionable.
      if (getVersionConflict(error)) return;
      toast.error(extractErrorMessage(error) || "Failed to update contract");
    },
  });
}

// FR-AI-07: proposes a clause rewrite. Nothing is cached or invalidated —
// it saves nothing until the user confirms via useUpdateClause.
export function useRegenerateClause() {
  return useMutation({
    mutationFn: ({ contractId, clauseId }: { contractId: string; clauseId: string }) =>
      contractActions.regenerateClause(contractId, clauseId),
    onError: (error) => {
      toast.error(extractErrorMessage(error) || "Couldn't regenerate this clause");
    },
  });
}

// Persists a confirmed clause rewrite. A stale version surfaces as a
// conflict banner in the confirm dialog (see copilot-assistant.tsx), not a
// generic toast — same pattern as useUpdateContract's 409 handling.
export function useUpdateClause() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      contractId,
      clauseId,
      data,
    }: {
      contractId: string;
      clauseId: string;
      data: { text: string; heading?: string; expected_version?: number };
    }) => contractActions.updateClause(contractId, clauseId, data),
    onSuccess: (_, { contractId }) => invalidateContract(queryClient, contractId),
    onError: (error) => {
      if (getVersionConflict(error)) return;
      toast.error(extractErrorMessage(error) || "Couldn't save the clause");
    },
  });
}

// FR-FIELD-05/06: retry one failed law domain, or the law report's summary.
export function useRetryLawDomain(contractId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (domain: string) => contractActions.retryLawDomain(contractId, domain),
    onSuccess: () => {
      toast.success("Domain check restarted");
      invalidateContract(queryClient, contractId);
    },
    onError: (error) => toast.error(extractErrorMessage(error) || "Couldn't restart the domain check"),
  });
}

export function useRetryLawSummary(contractId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => contractActions.retryLawSummary(contractId),
    onSuccess: () => {
      toast.success("Summary requested");
      invalidateContract(queryClient, contractId);
    },
    onError: (error) => toast.error(extractErrorMessage(error) || "Couldn't request the summary"),
  });
}

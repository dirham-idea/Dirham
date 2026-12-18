import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { extractErrorMessage } from "../api";
import { legalCaseActions, type CasePatch, type LegalCase } from "../legal-cases";

export const caseKeys = {
  all: ["legal-cases"] as const,
  catalog: () => [...caseKeys.all, "catalog"] as const,
  list: () => [...caseKeys.all, "list"] as const,
  one: (id: string) => [...caseKeys.all, "one", id] as const,
  preview: (id: string) => [...caseKeys.all, "preview", id] as const,
};

export function useCaseCatalog() {
  return useQuery({ queryKey: caseKeys.catalog(), queryFn: legalCaseActions.catalog, staleTime: Infinity });
}

export function useCases() {
  return useQuery({ queryKey: caseKeys.list(), queryFn: legalCaseActions.list });
}

// Polls while the notes are being read, so highlights appear on their own.
export function useCase(id: string) {
  return useQuery({
    queryKey: caseKeys.one(id),
    queryFn: () => legalCaseActions.get(id),
    refetchInterval: (q) => (q.state.data?.analysis.status === "running" ? 1500 : false),
  });
}

export function useCasePreview(id: string, enabled: boolean) {
  return useQuery({ queryKey: caseKeys.preview(id), queryFn: () => legalCaseActions.preview(id), enabled });
}

function useStoreCase() {
  const qc = useQueryClient();
  return (c: LegalCase) => {
    qc.setQueryData(caseKeys.one(c.id), c);
    qc.invalidateQueries({ queryKey: caseKeys.list() });
    qc.invalidateQueries({ queryKey: caseKeys.preview(c.id) });
  };
}

export function useCreateCase() {
  const store = useStoreCase();
  return useMutation({
    mutationFn: legalCaseActions.create,
    onSuccess: store,
    onError: (e) => toast.error(extractErrorMessage(e)),
  });
}

export function useUpdateCase(id: string) {
  const store = useStoreCase();
  return useMutation({
    mutationFn: (body: CasePatch) => legalCaseActions.update(id, body),
    onSuccess: store,
    onError: (e) => toast.error(extractErrorMessage(e)),
  });
}

export function useAnalyzeCase(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => legalCaseActions.analyze(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: caseKeys.one(id) }),
    onError: (e) => toast.error(extractErrorMessage(e)),
  });
}

export function useOpenCase(id: string) {
  const store = useStoreCase();
  return useMutation({
    mutationFn: () => legalCaseActions.open(id),
    onSuccess: (r) => store(r.case),
    onError: (e) => toast.error(extractErrorMessage(e)),
  });
}

export function useDeleteCase() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: legalCaseActions.remove,
    onSuccess: () => qc.invalidateQueries({ queryKey: caseKeys.list() }),
    onError: (e) => toast.error(extractErrorMessage(e)),
  });
}

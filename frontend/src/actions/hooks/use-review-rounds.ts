import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { extractErrorMessage } from "../api";
import { reviewRoundActions, type DecisionKind, type RequirementInput } from "../review-rounds";

export const reviewKeys = {
  decisions: (contractId: string) => ["contract", contractId, "decisions"] as const,
  requirements: (contractId: string) => ["contract", contractId, "requirements"] as const,
};

export function useDecisions(contractId: string, enabled = true) {
  return useQuery({
    queryKey: reviewKeys.decisions(contractId),
    queryFn: () => reviewRoundActions.getDecisions(contractId),
    enabled: !!contractId && enabled,
  });
}

export function useSetDecision(contractId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: { fingerprint: string; decision: DecisionKind; justification?: string | null }) =>
      reviewRoundActions.putDecision(contractId, input.fingerprint, {
        decision: input.decision,
        justification: input.justification,
      }),
    onSuccess: () => {
      toast.success("Decision recorded");
      queryClient.invalidateQueries({ queryKey: reviewKeys.decisions(contractId) });
    },
  });
}

export function useClearDecision(contractId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (fingerprint: string) => reviewRoundActions.clearDecision(contractId, fingerprint),
    onSuccess: () => {
      toast.success("Decision cleared");
      queryClient.invalidateQueries({ queryKey: reviewKeys.decisions(contractId) });
    },
    onError: (error) => toast.error(extractErrorMessage(error)),
  });
}

export function useRequirements(contractId: string) {
  return useQuery({
    queryKey: reviewKeys.requirements(contractId),
    queryFn: () => reviewRoundActions.getRequirements(contractId),
    enabled: !!contractId,
  });
}

export function useCreateRequirement(contractId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: RequirementInput) => reviewRoundActions.createRequirement(contractId, body),
    onSuccess: () => {
      toast.success("Requirement added");
      queryClient.invalidateQueries({ queryKey: reviewKeys.requirements(contractId) });
    },
  });
}

export function useDeleteRequirement(contractId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (requirementId: string) => reviewRoundActions.deleteRequirement(contractId, requirementId),
    onSuccess: () => {
      toast.success("Requirement removed");
      queryClient.invalidateQueries({ queryKey: reviewKeys.requirements(contractId) });
    },
    onError: (error) => toast.error(extractErrorMessage(error)),
  });
}

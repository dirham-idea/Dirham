import { useMutation, useQuery } from "@tanstack/react-query";
import { toast } from "sonner";
import { extractErrorMessage } from "../api";
import { projectActions } from "../projects";

export const projectKeys = {
  all: ["projects"] as const,
  list: () => [...projectKeys.all, "list"] as const,
  dashboard: (id: string) => [...projectKeys.all, "dashboard", id] as const,
};

export function useProjects() {
  return useQuery({ queryKey: projectKeys.list(), queryFn: projectActions.listProjects });
}

// Refetched on every mount, so coming back from a fixed contract shows the
// new counts straight away.
export function useProjectDashboard(id: string) {
  return useQuery({
    queryKey: projectKeys.dashboard(id),
    queryFn: () => projectActions.getDashboard(id),
    refetchOnMount: "always",
  });
}

export function useClaimLetter(projectId: string) {
  return useMutation({
    mutationFn: (obligationId: string) => projectActions.claimLetter(projectId, obligationId),
    onError: (error) => toast.error(extractErrorMessage(error)),
  });
}

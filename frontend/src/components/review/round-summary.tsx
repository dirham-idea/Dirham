import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ArrowCounterClockwiseIcon, CircleNotchIcon, GitDiffIcon, WarningCircleIcon } from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { approvalsActions, type RequirementResultStatus } from "@/actions/approvals";
import { extractErrorMessage } from "@/actions/api";

const REQUIREMENT_LABEL: Record<RequirementResultStatus, string> = {
  met: "Met",
  partial: "Partly met",
  not_met: "Not met",
  not_demonstrated: "Not shown",
  not_checked: "Not checked",
};

const REQUIREMENT_PILL: Record<RequirementResultStatus, string> = {
  met: "bg-green-500/10 text-green-700",
  partial: "bg-amber-500/10 text-amber-700",
  not_met: "bg-red-500/10 text-red-700",
  not_demonstrated: "bg-gray-500/10 text-gray-700",
  not_checked: "bg-gray-500/10 text-gray-700",
};

const FINDING_LABEL: Record<string, string> = {
  resolved: "Resolved",
  persisting: "Still open",
  regression: "Came back",
  new: "New",
  needs_review: "To look at",
  carried: "Unchanged",
};

// FR-REV-07: the last round, read from the stored round only, shown next
// to the approval action. Nothing here is computed in the browser.
export function RoundSummary({ contractId, canEdit }: { contractId: string; canEdit: boolean }) {
  const queryClient = useQueryClient();
  const { data: round, isLoading, error, refetch } = useQuery({
    queryKey: ["contract", contractId, "round", "latest"],
    queryFn: () => approvalsActions.getLatestRound(contractId),
  });
  const retry = useMutation({
    mutationFn: () => approvalsActions.retryRequirementCheck(contractId),
    onSuccess: () => {
      toast.success("Requirement check queued");
      queryClient.invalidateQueries({ queryKey: ["contract", contractId, "round", "latest"] });
    },
    onError: (err) => toast.error(extractErrorMessage(err)),
  });

  if (isLoading) return <div className="h-16 bg-muted rounded-lg animate-pulse" />;
  if (error) {
    return (
      <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
        Couldn't load the last review round.
        <Button variant="outline" size="sm" onClick={() => refetch()}>
          <ArrowCounterClockwiseIcon className="size-4" />
          Retry
        </Button>
      </div>
    );
  }
  if (!round) return null;

  if (round.status === "failed") {
    return (
      <p className="text-xs text-destructive flex items-center gap-1">
        <WarningCircleIcon className="size-3.5" />
        Couldn't compare v{round.to_version} with the previous version: {round.error}
      </p>
    );
  }

  const req = round.requirements;
  const findingCounts = Object.entries(round.findings.counts).filter(([s, n]) => n > 0 && s !== "carried");

  return (
    <div className="space-y-3 pt-2 border-t">
      <h4 className="text-xs font-semibold uppercase text-muted-foreground flex items-center gap-1.5">
        <GitDiffIcon className="size-4" />
        v{round.from_version} → v{round.to_version}
      </h4>
      {!round.comparable && <p className="text-xs text-muted-foreground">{round.reason}</p>}

      {req.check.status !== "none" && (
        <div className="space-y-1.5">
          <p className="text-xs font-medium">Your requirements</p>
          {req.check.status === "failed" && (
            <div className="flex items-center justify-between gap-2 text-xs text-destructive">
              <span>The requirement check failed: {req.check.error}</span>
              <Button
                variant="outline"
                size="sm"
                disabled={!canEdit || retry.isPending}
                title={!canEdit ? "Requires Editor role or higher" : undefined}
                onClick={() => retry.mutate()}
              >
                {retry.isPending ? (
                  <CircleNotchIcon className="size-4 animate-spin" />
                ) : (
                  <ArrowCounterClockwiseIcon className="size-4" />
                )}
                Retry
              </Button>
            </div>
          )}
          <ul className="space-y-1">
            {req.results.map((r) => (
              <li key={r.requirement_id} className="flex items-start gap-2 text-xs">
                <span className={`shrink-0 px-2 py-0.5 rounded-full font-medium ${REQUIREMENT_PILL[r.status]}`}>
                  {REQUIREMENT_LABEL[r.status]}
                </span>
                <span className="min-w-0" dir="auto" title={r.explanation}>
                  {r.expected}
                  {r.clause_id ? <span className="text-muted-foreground"> · clause {r.clause_id}</span> : null}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {findingCounts.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {findingCounts.map(([status, n]) => (
            <span key={status} className="px-2 py-0.5 rounded-full text-xs bg-muted text-foreground">
              {FINDING_LABEL[status] ?? status}: {n}
            </span>
          ))}
        </div>
      )}

      {round.unrequested_changes.length > 0 && (
        <p className="text-xs text-amber-700">
          {round.unrequested_changes.length} change{round.unrequested_changes.length > 1 ? "s" : ""} you didn't ask
          for (clause{round.unrequested_changes.length > 1 ? "s" : ""}{" "}
          {round.unrequested_changes.map((c) => c.to_clause_id ?? c.from_clause_id).join(", ")})
        </p>
      )}
    </div>
  );
}

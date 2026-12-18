import { useEffect, useMemo, useState } from "react";
import { format } from "date-fns";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  ArrowCounterClockwiseIcon,
  CircleNotchIcon,
  GitDiffIcon,
  ScalesIcon,
  WarningIcon,
} from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { extractErrorMessage } from "@/actions/api";
import type { Clause } from "@/actions/contracts";
import {
  approvalsActions,
  type ClauseChange,
  type RequirementResultStatus,
  type RoundFinding,
  type RoundReport,
} from "@/actions/approvals";
import { useDecisions } from "@/actions/hooks/use-review-rounds";
import { wordDiff, type DiffPart } from "@/lib/word-diff";
import { DecisionPill, FindingDecisionControl } from "./finding-decision";
import { OwnerRequirements } from "./owner-requirements";

const FINDING_GROUPS: { status: string; label: string; tone: string }[] = [
  { status: "regression", label: "Came back", tone: "bg-red-500/10 text-red-700" },
  { status: "new", label: "New", tone: "bg-orange-500/10 text-orange-700" },
  { status: "persisting", label: "Still open", tone: "bg-amber-500/10 text-amber-700" },
  { status: "needs_review", label: "To look at", tone: "bg-blue-500/10 text-blue-700" },
  { status: "resolved", label: "Resolved", tone: "bg-green-500/10 text-green-700" },
  { status: "carried", label: "Unchanged", tone: "bg-gray-500/10 text-gray-700" },
];

const REQUIREMENT_LABEL: Record<RequirementResultStatus, string> = {
  met: "Met",
  partial: "Partly met",
  not_met: "Not met",
  not_demonstrated: "Not shown",
  not_checked: "Not checked",
};

const REQUIREMENT_TONE: Record<RequirementResultStatus, string> = {
  met: "bg-green-500/10 text-green-700",
  partial: "bg-amber-500/10 text-amber-700",
  not_met: "bg-red-500/10 text-red-700",
  not_demonstrated: "bg-gray-500/10 text-gray-700",
  not_checked: "bg-gray-500/10 text-gray-700",
};

const APPROVAL_LABEL: Record<string, string> = {
  pending: "Review pending",
  approved: "Approved",
  changes_requested: "Changes requested",
  superseded: "Superseded",
};

function DiffText({ parts, side }: { parts: DiffPart[]; side: "left" | "right" }) {
  return (
    <p dir="auto" className="text-sm whitespace-pre-wrap leading-relaxed">
      {parts.map((p, i) =>
        p.kind === "same" ? (
          <span key={i}>{p.text}</span>
        ) : side === "left" ? (
          <del key={i} className="bg-red-500/10 text-red-800 decoration-red-400">
            {p.text}
          </del>
        ) : (
          <ins key={i} className="bg-green-500/10 text-green-800 no-underline">
            {p.text}
          </ins>
        )
      )}
    </p>
  );
}

function ClauseDiffRow({
  change,
  findings,
  unrequested,
}: {
  change: ClauseChange;
  findings: RoundFinding[];
  unrequested: boolean;
}) {
  const diff = useMemo(
    () => (change.kind === "modified" ? wordDiff(change.before ?? "", change.after ?? "") : null),
    [change]
  );
  const label =
    change.kind === "added"
      ? `Added · clause ${change.to_clause_id}`
      : change.kind === "removed"
        ? `Removed · clause ${change.from_clause_id}`
        : change.from_clause_id === change.to_clause_id
          ? `Clause ${change.to_clause_id}`
          : `Clause ${change.from_clause_id} → ${change.to_clause_id}`;
  return (
    <div className={`grid gap-3 lg:grid-cols-[1fr_1fr_14rem] p-3 rounded-lg border ${unrequested ? "border-amber-400 bg-amber-500/5" : "border-border/60"}`}>
      <div className="lg:col-span-3 flex flex-wrap items-center gap-2 text-xs">
        <span className="font-medium">{label}</span>
        {unrequested && (
          <span className="px-2 py-0.5 rounded-full bg-amber-500/10 text-amber-700 font-medium">Not requested</span>
        )}
      </div>
      <div className="min-w-0">
        {change.kind === "added" ? (
          <p className="text-xs text-muted-foreground italic">Not in the previous version</p>
        ) : diff ? (
          <DiffText parts={diff.left} side="left" />
        ) : (
          <p dir="auto" className="text-sm whitespace-pre-wrap bg-red-500/5">{change.before}</p>
        )}
      </div>
      <div className="min-w-0">
        {change.kind === "removed" ? (
          <p className="text-xs text-muted-foreground italic">Not in this version</p>
        ) : diff ? (
          <DiffText parts={diff.right} side="right" />
        ) : (
          <p dir="auto" className="text-sm whitespace-pre-wrap bg-green-500/5">{change.after}</p>
        )}
      </div>
      <div className="space-y-1.5">
        {findings.length === 0 ? (
          <p className="text-xs text-muted-foreground">No findings on this clause</p>
        ) : (
          findings.map((f) => {
            const group = FINDING_GROUPS.find((g) => g.status === f.status);
            return (
              <div key={`${f.status}-${f.fingerprint}`} className="text-xs">
                <span className={`px-2 py-0.5 rounded-full font-medium ${group?.tone ?? "bg-muted"}`}>
                  {group?.label ?? f.status}
                </span>{" "}
                <span dir="auto">{f.title ?? "Untitled finding"}</span>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}

function RoundReportCard({
  report,
  contractId,
  isLatest,
  canEdit,
  clauses,
}: {
  report: RoundReport;
  contractId: string;
  isLatest: boolean;
  canEdit: boolean;
  clauses: Clause[];
}) {
  const queryClient = useQueryClient();
  const decisions = useDecisions(contractId, isLatest);
  const decisionByFp = new Map((decisions.data?.decisions ?? []).map((d) => [d.fingerprint, d]));
  const retry = useMutation({
    mutationFn: () => approvalsActions.retryRequirementCheck(contractId),
    onSuccess: () => {
      toast.success("Requirement check queued");
      queryClient.invalidateQueries({ queryKey: ["contract", contractId, "rounds"] });
    },
    onError: (err) => toast.error(extractErrorMessage(err)),
  });

  const unrequestedKeys = new Set(report.unrequested_changes.map((c) => `${c.from_clause_id}|${c.to_clause_id}`));
  const changed = report.clause_changes.filter((c) => c.kind !== "unchanged");
  // Unrequested changes first: they're what the counterparty slipped in.
  changed.sort(
    (a, b) =>
      Number(unrequestedKeys.has(`${b.from_clause_id}|${b.to_clause_id}`)) -
      Number(unrequestedKeys.has(`${a.from_clause_id}|${a.to_clause_id}`))
  );
  const unchangedCount = report.clause_changes.length - changed.length;
  const allFindings = Object.values(report.findings.by_status).flat();
  const findingsFor = (c: ClauseChange) =>
    allFindings.filter((f) => f.clause_ids.some((id) => id === c.to_clause_id || id === c.from_clause_id));

  if (report.status === "failed") {
    return (
      <div className="p-6 border rounded-xl shadow-island bg-card">
        <p className="text-sm text-destructive flex items-center gap-2">
          <WarningIcon className="size-4" />
          Couldn't compare v{report.to_version} with v{report.from_version}: {report.error}
        </p>
        <p className="text-xs text-muted-foreground mt-2">Run the compliance check again to rebuild this round.</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {report.unrequested_changes.length > 0 && (
        <div className="p-4 rounded-xl border border-amber-300 bg-amber-500/5">
          <p className="text-sm font-medium text-amber-800 flex items-center gap-2">
            <WarningIcon className="size-4" />
            {report.unrequested_changes.length} change{report.unrequested_changes.length > 1 ? "s" : ""} you didn't ask for
          </p>
          <p className="text-xs text-amber-800/80 mt-1">
            Clause{report.unrequested_changes.length > 1 ? "s" : ""}{" "}
            {report.unrequested_changes.map((c) => c.to_clause_id ?? c.from_clause_id).join(", ")}. They're shown first in
            the comparison below.
          </p>
        </div>
      )}

      {!report.comparable && (
        <p className="text-sm text-muted-foreground p-4 border rounded-xl bg-card">
          {report.reason ?? "No previous analysis to compare with: every finding is shown as new."}
        </p>
      )}

      <div className="p-6 border rounded-xl shadow-island bg-card space-y-3">
        <h3 className="text-base font-semibold">Your requirements</h3>
        {report.requirements.check.status === "none" ? (
          <p className="text-sm text-muted-foreground">No requirements were written for this version.</p>
        ) : (
          <>
            {report.requirements.check.status === "failed" && (
              <div className="flex flex-wrap items-center justify-between gap-2 p-3 rounded-lg bg-red-500/5 text-sm text-destructive">
                <span>The requirement check failed: {report.requirements.check.error}</span>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={!isLatest || !canEdit || retry.isPending}
                  title={
                    !isLatest
                      ? "Only the latest round can be checked again"
                      : !canEdit
                        ? "Requires Editor role or higher"
                        : undefined
                  }
                  onClick={() => retry.mutate()}
                >
                  {retry.isPending ? <CircleNotchIcon className="size-4 animate-spin" /> : <ArrowCounterClockwiseIcon className="size-4" />}
                  Retry
                </Button>
              </div>
            )}
            <div className="flex flex-wrap gap-1.5">
              {(Object.keys(REQUIREMENT_LABEL) as RequirementResultStatus[])
                .filter((s) => report.requirements.counts[s] > 0)
                .map((s) => (
                  <span key={s} className={`px-2.5 py-1 rounded-full text-xs font-medium ${REQUIREMENT_TONE[s]}`}>
                    {REQUIREMENT_LABEL[s]}: {report.requirements.counts[s]}
                  </span>
                ))}
            </div>
            <ul className="space-y-2">
              {report.requirements.results.map((r) => (
                <li key={r.requirement_id} className="p-3 rounded-lg border border-border/60 text-sm space-y-1">
                  <div className="flex items-start gap-2">
                    <span className={`shrink-0 px-2 py-0.5 rounded-full text-xs font-medium ${REQUIREMENT_TONE[r.status]}`}>
                      {REQUIREMENT_LABEL[r.status]}
                    </span>
                    <span dir="auto">{r.expected}</span>
                  </div>
                  {r.quote && (
                    <blockquote dir="auto" className="text-xs border-s-2 ps-2 text-muted-foreground">
                      Clause {r.clause_id}: “{r.quote}”
                    </blockquote>
                  )}
                  {r.explanation && <p className="text-xs text-muted-foreground">{r.explanation}</p>}
                </li>
              ))}
            </ul>
          </>
        )}
      </div>

      <div className="p-6 border rounded-xl shadow-island bg-card space-y-4">
        <h3 className="text-base font-semibold">Findings</h3>
        {allFindings.length === 0 && <p className="text-sm text-muted-foreground">No findings in either version.</p>}
        {FINDING_GROUPS.filter((g) => (report.findings.by_status[g.status] ?? []).length > 0).map((g) => (
          <div key={g.status} className="space-y-2">
            <p className="text-xs font-semibold uppercase text-muted-foreground">
              {g.label} · {report.findings.by_status[g.status].length}
            </p>
            <ul className="space-y-2">
              {report.findings.by_status[g.status].map((f) => {
                const decision = decisionByFp.get(f.fingerprint);
                return (
                  <li key={f.fingerprint} className="p-3 rounded-lg border border-border/60 space-y-2">
                    <div className="flex flex-wrap items-center gap-2 text-sm">
                      <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${g.tone}`}>{g.label}</span>
                      <span dir="auto" className="font-medium">{f.title ?? "Untitled finding"}</span>
                      {f.severity && <span className="text-xs text-muted-foreground capitalize">{f.severity}</span>}
                      {f.clause_ids.length > 0 && (
                        <span className="text-xs text-muted-foreground">clause {f.clause_ids.join(", ")}</span>
                      )}
                      {isLatest && decision && <DecisionPill decision={decision} />}
                    </div>
                    {f.reason && <p className="text-xs text-muted-foreground">{f.reason}</p>}
                    {f.previous_decision && (
                      <p className="text-xs text-muted-foreground">
                        Previous decision: {f.previous_decision.replace("_", " ")}
                        {f.previous_decision_by ? ` by ${f.previous_decision_by}` : ""}. Decide again on this version.
                      </p>
                    )}
                    {isLatest && g.status !== "resolved" && (
                      <FindingDecisionControl
                        contractId={contractId}
                        fingerprint={f.fingerprint}
                        decision={decision}
                        canEdit={canEdit}
                      />
                    )}
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </div>

      <div className="p-6 border rounded-xl shadow-island bg-card space-y-3">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h3 className="text-base font-semibold flex items-center gap-2">
            <GitDiffIcon className="size-5" />
            v{report.from_version} and v{report.to_version}, clause by clause
          </h3>
          <span className="text-xs text-muted-foreground">
            {changed.length} changed · {unchangedCount} unchanged
          </span>
        </div>
        <div className="hidden lg:grid grid-cols-[1fr_1fr_14rem] gap-3 px-3 text-xs font-semibold text-muted-foreground uppercase">
          <span>v{report.from_version}</span>
          <span>v{report.to_version}</span>
          <span>Findings</span>
        </div>
        {changed.length === 0 ? (
          <p className="text-sm text-muted-foreground">No clause changed between these versions.</p>
        ) : (
          <div className="space-y-2">
            {changed.map((c) => (
              <ClauseDiffRow
                key={`${c.kind}-${c.from_clause_id}-${c.to_clause_id}`}
                change={c}
                findings={findingsFor(c)}
                unrequested={unrequestedKeys.has(`${c.from_clause_id}|${c.to_clause_id}`)}
              />
            ))}
          </div>
        )}
      </div>

      {isLatest && clauses.length > 0 && <OwnerRequirements contractId={contractId} clauses={clauses} canEdit={canEdit} />}
    </div>
  );
}

// FR-REV-07 (#82): the rounds timeline and each round's report, read from
// the stored rounds only.
export function ContractRounds({ contractId, clauses, canEdit }: { contractId: string; clauses: Clause[]; canEdit: boolean }) {
  const rounds = useQuery({
    queryKey: ["contract", contractId, "rounds"],
    queryFn: () => approvalsActions.listRounds(contractId),
  });
  const [selected, setSelected] = useState<number | null>(null);
  const latest = rounds.data?.length ? rounds.data[rounds.data.length - 1].to_version : null;
  useEffect(() => {
    if (selected === null && latest !== null) setSelected(latest);
  }, [latest, selected]);
  const report = useQuery({
    queryKey: ["contract", contractId, "rounds", selected],
    queryFn: () => approvalsActions.getRound(contractId, selected as number),
    enabled: selected !== null,
  });

  return (
    <div className="space-y-6">
      <p className="text-xs text-muted-foreground flex items-center gap-2 p-3 rounded-lg bg-muted">
        <ScalesIcon className="size-4 shrink-0" />
        Decision support for a qualified lawyer, who makes the decision. This is not legal advice.
      </p>

      {rounds.isLoading && (
        <div className="space-y-2">
          {[0, 1, 2].map((i) => (
            <div key={i} className="h-14 bg-muted rounded-lg animate-pulse" />
          ))}
        </div>
      )}

      {rounds.error && (
        <div className="p-6 border rounded-xl bg-card text-center">
          <p className="text-sm text-muted-foreground mb-3">Couldn't load the review rounds.</p>
          <Button variant="outline" size="sm" onClick={() => rounds.refetch()}>
            <ArrowCounterClockwiseIcon className="size-4" />
            Retry
          </Button>
        </div>
      )}

      {rounds.data && rounds.data.length === 0 && (
        <div className="p-6 border rounded-xl bg-card text-center space-y-1">
          <p className="text-sm font-medium">No previous analysis to compare</p>
          <p className="text-sm text-muted-foreground">
            Upload the counterparty's next version and run the check: each new version is compared with the last.
          </p>
        </div>
      )}

      {rounds.data && rounds.data.length > 0 && (
        <div className="grid gap-6 lg:grid-cols-[16rem_1fr]">
          <ol className="space-y-2" aria-label="Review rounds">
            <li className="text-xs text-muted-foreground px-3">v{rounds.data[0].from_version} · first checked version</li>
            {rounds.data.map((r) => {
              const open = r.counts.new + r.counts.regression + r.counts.persisting;
              return (
                <li key={r.id}>
                  <button
                    type="button"
                    onClick={() => setSelected(r.to_version)}
                    aria-current={selected === r.to_version ? "true" : undefined}
                    className={`w-full text-start p-3 rounded-lg border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
                      selected === r.to_version ? "border-primary bg-primary/5" : "border-border/60 bg-card hover:bg-muted/50"
                    }`}
                  >
                    <p className="text-sm font-medium">
                      v{r.from_version} → v{r.to_version}
                      {r.status === "failed" && <span className="ms-2 text-xs text-destructive">failed</span>}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {format(new Date(r.uploaded_at ?? r.computed_at), "d MMM yyyy")}
                      {r.uploaded_by ? ` · ${r.uploaded_by}` : ""}
                    </p>
                    <p className="text-xs mt-1">
                      {r.counts.resolved} resolved · {open} open
                      {r.unrequested_changes > 0 && <span className="text-amber-700"> · {r.unrequested_changes} not requested</span>}
                    </p>
                    {r.approval_status && <p className="text-xs text-muted-foreground">{APPROVAL_LABEL[r.approval_status]}</p>}
                  </button>
                </li>
              );
            })}
          </ol>

          <div>
            {report.isLoading && <div className="h-64 bg-muted rounded-xl animate-pulse" />}
            {report.error && (
              <div className="p-6 border rounded-xl bg-card text-center">
                <p className="text-sm text-muted-foreground mb-3">Couldn't load this round.</p>
                <Button variant="outline" size="sm" onClick={() => report.refetch()}>
                  <ArrowCounterClockwiseIcon className="size-4" />
                  Retry
                </Button>
              </div>
            )}
            {report.data && (
              <RoundReportCard
                report={report.data}
                contractId={contractId}
                isLatest={report.data.to_version === latest}
                canEdit={canEdit}
                clauses={clauses}
              />
            )}
          </div>
        </div>
      )}
    </div>
  );
}

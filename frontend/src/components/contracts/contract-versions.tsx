import { format } from "date-fns";
import {
  ArrowCounterClockwiseIcon,
  ClockCounterClockwiseIcon,
  HashIcon,
} from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { useContractVersions } from "@/actions/hooks/use-contracts";
import type { ContractVersionEntry } from "@/actions/contracts";

function describeChange(entry: ContractVersionEntry): string {
  if (entry.changed_fields.length === 0) return "No tracked fields changed";
  const labels = entry.changed_fields.map((f) =>
    f === "clauses" ? "clause text" : f
  );
  return `Changed ${labels.join(", ")}`;
}

function DiffBadge({ diff }: { diff: ContractVersionEntry["diff_summary"] }) {
  if (!diff.changed) {
    return <span className="text-xs text-muted-foreground">No content change</span>;
  }
  return (
    <span className="text-xs font-medium">
      <span className="text-green-700">+{diff.lines_added}</span>{" "}
      <span className="text-destructive">-{diff.lines_removed}</span>
    </span>
  );
}

interface ContractVersionsProps {
  contractId: string;
  // Set when an Activity entry's "v{N}" link is clicked (#47 follow-up) —
  // rings that row so the jump from Activity is visible, not just a
  // silent scroll.
  highlightedVersion?: number | null;
}

export function ContractVersions({ contractId, highlightedVersion }: ContractVersionsProps) {
  const { data: versions, isLoading, error, refetch } = useContractVersions(contractId);

  return (
    <div className="p-6 border rounded-xl shadow-island bg-card">
      <h3 className="text-lg font-semibold flex items-center gap-2 mb-4">
        <ClockCounterClockwiseIcon className="size-5 text-primary" />
        Versions
      </h3>

      {isLoading && (
        <div className="space-y-2">
          {[0, 1, 2].map((i) => (
            <div key={i} className="h-12 bg-muted rounded-lg animate-pulse" />
          ))}
        </div>
      )}

      {!isLoading && error && (
        <div className="text-center py-8">
          <p className="text-sm text-muted-foreground mb-3">
            Couldn't load version history.
          </p>
          <Button variant="outline" size="sm" onClick={() => refetch()}>
            <ArrowCounterClockwiseIcon className="size-4" />
            Retry
          </Button>
        </div>
      )}

      {!isLoading && !error && versions?.length === 0 && (
        <p className="text-sm text-muted-foreground py-4">
          No saves recorded yet. Every edit you make will show up here.
        </p>
      )}

      {!isLoading && !error && !!versions?.length && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-muted/60">
                <th className="p-4 text-left font-semibold">Version</th>
                <th className="p-4 text-left font-semibold">Change</th>
                <th className="p-4 text-left font-semibold">Diff</th>
                <th className="p-4 text-left font-semibold">Content hash</th>
                <th className="p-4 text-left font-semibold">Author</th>
                <th className="p-4 text-left font-semibold">When</th>
              </tr>
            </thead>
            <tbody>
              {versions.map((entry) => (
                <tr
                  key={entry.id}
                  id={`version-${entry.version}`}
                  className={`border-t transition-colors ${
                    entry.version === highlightedVersion
                      ? "border-primary bg-primary/5 ring-2 ring-primary/40 ring-inset"
                      : "border-border/50"
                  }`}
                >
                  <td className="p-4 font-medium">v{entry.version}</td>
                  <td className="p-4">{describeChange(entry)}</td>
                  <td className="p-4">
                    <DiffBadge diff={entry.diff_summary} />
                  </td>
                  <td className="p-4 text-muted-foreground font-mono text-xs">
                    <span className="inline-flex items-center gap-1" title={entry.content_hash}>
                      <HashIcon className="size-3" />
                      {entry.content_hash.slice(0, 10)}
                    </span>
                  </td>
                  <td className="p-4 text-muted-foreground font-mono text-xs">
                    {entry.author_id.slice(0, 8)}
                  </td>
                  <td className="p-4 text-muted-foreground text-xs">
                    {format(new Date(entry.created_at), "MMM d, h:mm a")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

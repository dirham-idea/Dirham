import { format } from "date-fns";
import { useState } from "react";
import { toast } from "sonner";
import {
  ArrowCounterClockwiseIcon,
  CircleNotchIcon,
  ClockCounterClockwiseIcon,
  DownloadSimpleIcon,
  HashIcon,
} from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { useContractVersions } from "@/actions/hooks/use-contracts";
import { contractActions, type ContractVersionEntry } from "@/actions/contracts";
import { extractErrorMessage } from "@/actions/api";

function describeChange(entry: ContractVersionEntry): string {
  // FR-REV-02: the record extraction writes for a version that had none,
  // to keep that version's clauses.
  if (entry.source === "extraction") return "Clauses extracted";
  // FR-REV-01: a version uploaded as a new review round.
  if (entry.source === "upload") {
    const what = entry.file_name ? `New version uploaded: ${entry.file_name}` : "New version pasted as text";
    return entry.previous_file_name ? `${what} (replaces ${entry.previous_file_name})` : what;
  }
  if (entry.changed_fields.length === 0) return "No tracked fields changed";
  const labels = entry.changed_fields.map((f) =>
    f === "clauses" ? "clause text" : f
  );
  return `Changed ${labels.join(", ")}`;
}

function DiffBadge({ entry }: { entry: ContractVersionEntry }) {
  const diff = entry.diff_summary;
  // A file version's text only exists once extraction has read it, so
  // there is no line diff to show at upload time.
  if (entry.source === "upload" && entry.file_name) {
    return <span className="text-xs text-muted-foreground">New file</span>;
  }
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

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export function ContractVersions({ contractId, highlightedVersion }: ContractVersionsProps) {
  const { data: versions, isLoading, error, refetch } = useContractVersions(contractId);
  const [downloading, setDownloading] = useState<number | null>(null);

  const download = async (version: number, filename: string | null) => {
    setDownloading(version);
    try {
      const blob = await contractActions.getVersionFile(contractId, version);
      downloadBlob(blob, filename || `contract-v${version}`);
    } catch (err) {
      toast.error(extractErrorMessage(err) || "Couldn't download this version's file.");
    } finally {
      setDownloading(null);
    }
  };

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
                <th className="p-4 text-left font-semibold">
                  <span className="sr-only">File</span>
                </th>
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
                    <DiffBadge entry={entry} />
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
                  <td className="p-4 whitespace-nowrap">
                    {entry.has_file ? (
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => download(entry.version, entry.file_name)}
                        disabled={downloading === entry.version}
                        aria-label={`Download the file of v${entry.version}`}
                      >
                        {downloading === entry.version ? (
                          <CircleNotchIcon className="size-4 animate-spin" />
                        ) : (
                          <DownloadSimpleIcon className="size-4" />
                        )}
                        File
                      </Button>
                    ) : (
                      <span className="text-xs text-muted-foreground">No file</span>
                    )}
                    {/* The file this upload replaced: the only way back to
                        a version that has no row of its own, such as v1. */}
                    {entry.source === "upload" && entry.previous_file_name && entry.version > 1 && (
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => download(entry.version - 1, entry.previous_file_name)}
                        disabled={downloading === entry.version - 1}
                        aria-label={`Download the file this version replaced, ${entry.previous_file_name}`}
                      >
                        {downloading === entry.version - 1 ? (
                          <CircleNotchIcon className="size-4 animate-spin" />
                        ) : (
                          <DownloadSimpleIcon className="size-4" />
                        )}
                        Previous
                      </Button>
                    )}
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

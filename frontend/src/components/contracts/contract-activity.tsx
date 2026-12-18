import { useQuery } from "@tanstack/react-query";
import { format } from "date-fns";
import { CircleNotchIcon, ClockCounterClockwiseIcon, CloudArrowUpIcon, PulseIcon } from "@phosphor-icons/react";
import { activityActions, type ActivityEntry } from "@/actions/activity";
import { Button } from "@/components/ui/button";
import { useSyncContract } from "@/actions/hooks/use-integrations";

const ACTION_LABELS: Record<string, string> = {
  "contract.created": "created this contract",
  "contract.updated": "updated this contract",
  "contract.status_changed": "changed the status",
  "contract.deleted": "deleted this contract",
  "comment.created": "added a comment",
  "contract.clause_updated": "rewrote a clause",
  "contract.version_uploaded": "uploaded a new version",
  "contract.jurisdiction_updated": "corrected the jurisdictions",
  "contract.signed": "signed the contract",
  "contract.manual_sync": "synced the contract",
  "contract.extraction_done": "Clauses read from the document",
  "contract.compliance_done": "Compliance check finished",
  "approval.assigned": "assigned a reviewer",
  "approval.decided": "recorded a decision",
};

function describeEntry(entry: { action_type: string; metadata: Record<string, unknown> }) {
  const label = ACTION_LABELS[entry.action_type] || entry.action_type;
  if (entry.action_type === "contract.status_changed" && entry.metadata.new_status) {
    return `${label} to "${entry.metadata.new_status}"`;
  }
  return label;
}

// #47 follow-up: contract.updated/contract.clause_updated entries carry the
// resulting version number (see app/api/contract.py) so this entry can point
// at its real ContractVersion snapshot instead of just naming which fields
// changed.
function entryVersion(entry: ActivityEntry): number | null {
  const version = entry.metadata.version;
  return typeof version === "number" ? version : null;
}

interface ContractActivityProps {
  contractId: string;
  onViewVersion?: (version: number) => void;
}

export function ContractActivity({ contractId, onViewVersion }: ContractActivityProps) {
  const { data: entries, isLoading } = useQuery({
    queryKey: ["activity", "contract", contractId],
    queryFn: () => activityActions.getContractFeed(contractId),
  });
  const syncContract = useSyncContract();

  return (
    <div className="p-6 border rounded-xl shadow-island bg-card">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-lg font-semibold flex items-center gap-2">
          <PulseIcon className="size-5 text-primary" />
          Activity
        </h3>
        <Button
          variant="outline"
          size="sm"
          disabled={syncContract.isPending}
          onClick={() => syncContract.mutate(contractId)}
          title="Push this contract's latest status and compliance summary to connected integrations"
        >
          {syncContract.isPending ? (
            <CircleNotchIcon className="size-4 animate-spin" />
          ) : (
            <CloudArrowUpIcon className="size-4" />
          )}
          Sync now
        </Button>
      </div>

      {isLoading && <p className="text-sm text-muted-foreground">Loading activity...</p>}

      {!isLoading && entries?.length === 0 && (
        <p className="text-sm text-muted-foreground">No activity yet on this contract.</p>
      )}

      <div className="space-y-3">
        {entries?.map((entry) => {
          const version = entryVersion(entry);
          return (
            <div
              key={entry.id}
              className="flex items-start justify-between p-3 border rounded-lg text-sm"
            >
              <span>{describeEntry(entry)}</span>
              <div className="flex items-center gap-3 shrink-0 ml-3">
                {version !== null && onViewVersion && (
                  <button
                    onClick={() => onViewVersion(version)}
                    className="flex items-center gap-1 text-xs text-primary hover:underline"
                  >
                    <ClockCounterClockwiseIcon className="size-3.5" />
                    v{version}
                  </button>
                )}
                <span className="text-xs text-muted-foreground">
                  {format(new Date(entry.created_at), "MMM d, h:mm a")}
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

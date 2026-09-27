import { useQuery } from "@tanstack/react-query";
import { format } from "date-fns";
import { PulseIcon } from "@phosphor-icons/react";
import { activityActions } from "@/actions/activity";

const ACTION_LABELS: Record<string, string> = {
  "contract.created": "created this contract",
  "contract.updated": "updated this contract",
  "contract.status_changed": "changed the status",
  "contract.deleted": "deleted this contract",
  "comment.created": "added a comment",
};

function describeEntry(entry: { action_type: string; metadata: Record<string, unknown> }) {
  const label = ACTION_LABELS[entry.action_type] || entry.action_type;
  if (entry.action_type === "contract.status_changed" && entry.metadata.new_status) {
    return `${label} to "${entry.metadata.new_status}"`;
  }
  return label;
}

interface ContractActivityProps {
  contractId: string;
}

export function ContractActivity({ contractId }: ContractActivityProps) {
  const { data: entries, isLoading } = useQuery({
    queryKey: ["activity", "contract", contractId],
    queryFn: () => activityActions.getContractFeed(contractId),
  });

  return (
    <div className="p-6 border rounded-xl shadow-island bg-card">
      <h3 className="text-lg font-semibold flex items-center gap-2 mb-4">
        <PulseIcon className="size-5 text-primary" />
        Activity
      </h3>

      {isLoading && <p className="text-sm text-muted-foreground">Loading activity...</p>}

      {!isLoading && entries?.length === 0 && (
        <p className="text-sm text-muted-foreground">No activity yet on this contract.</p>
      )}

      <div className="space-y-3">
        {entries?.map((entry) => (
          <div
            key={entry.id}
            className="flex items-start justify-between p-3 border rounded-lg text-sm"
          >
            <span>{describeEntry(entry)}</span>
            <span className="text-xs text-muted-foreground shrink-0 ml-3">
              {format(new Date(entry.created_at), "MMM d, h:mm a")}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

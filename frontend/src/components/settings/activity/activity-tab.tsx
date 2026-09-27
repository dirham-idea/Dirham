import { useQuery } from "@tanstack/react-query";
import { format } from "date-fns";
import { CircleNotchIcon, PulseIcon, ShieldCheckIcon, ShieldWarningIcon } from "@phosphor-icons/react";
import { activityActions } from "@/actions/activity";
import { organizationsActions } from "@/actions/organizations";

const ACTION_LABELS: Record<string, string> = {
  "contract.created": "created a contract",
  "contract.updated": "updated a contract",
  "contract.status_changed": "changed contract status",
  "contract.deleted": "deleted a contract",
  "member.invited": "invited a member",
  "member.role_changed": "changed a member's role",
  "member.removed": "removed a member",
  "comment.created": "commented on a contract",
};

function describeEntry(entry: { action_type: string; metadata: Record<string, unknown> }) {
  const label = ACTION_LABELS[entry.action_type] || entry.action_type;
  if (entry.action_type === "contract.status_changed" && entry.metadata.new_status) {
    return `${label} to "${entry.metadata.new_status}"`;
  }
  return label;
}

export function ActivityTab() {
  const { data: org } = useQuery({
    queryKey: ["org", "me"],
    queryFn: organizationsActions.getMyOrg,
  });

  const { data: entries, isLoading } = useQuery({
    queryKey: ["activity", "feed"],
    queryFn: () => activityActions.getFeed(),
  });

  const { data: verification, isFetching: isVerifying, refetch: verify } = useQuery({
    queryKey: ["activity", "verify"],
    queryFn: activityActions.verifyChain,
    enabled: false,
  });

  const isAdmin = org?.role === "admin";

  return (
    <div className="p-6 border rounded-xl shadow-island bg-card">
      <div className="flex items-center justify-between mb-6">
        <h3 className="text-lg font-semibold flex items-center gap-2">
          <PulseIcon className="size-5 text-primary" />
          Activity Feed
        </h3>

        {isAdmin && (
          <button
            onClick={() => verify()}
            disabled={isVerifying}
            className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-full border hover:bg-muted transition-colors"
          >
            {isVerifying ? (
              <CircleNotchIcon className="size-3.5 animate-spin" />
            ) : verification?.valid === false ? (
              <ShieldWarningIcon className="size-3.5 text-destructive" />
            ) : verification?.valid === true ? (
              <ShieldCheckIcon className="size-3.5 text-green-500" />
            ) : (
              <ShieldCheckIcon className="size-3.5 text-muted-foreground" />
            )}
            Verify integrity
          </button>
        )}
      </div>

      {verification && (
        <div
          className={`mb-4 text-sm px-3 py-2 rounded-lg ${
            verification.valid
              ? "bg-green-500/10 text-green-700"
              : "bg-destructive/10 text-destructive"
          }`}
        >
          <p>
            {verification.valid
              ? `Chain intact — ${verification.checked} entries checked.`
              : `Tampering detected — entry ${verification.broken_at} doesn't match the chain.`}
          </p>
          <p className="mt-1 text-xs text-muted-foreground">{verification.guarantee}</p>
        </div>
      )}

      {isLoading && <p className="text-sm text-muted-foreground">Loading activity...</p>}

      {!isLoading && entries?.length === 0 && (
        <p className="text-sm text-muted-foreground">No activity yet.</p>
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

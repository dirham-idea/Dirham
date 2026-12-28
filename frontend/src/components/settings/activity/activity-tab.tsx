import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { format } from "date-fns";
import {
  CircleNotchIcon,
  DownloadSimpleIcon,
  PulseIcon,
  ShieldCheckIcon,
  ShieldWarningIcon,
  TrashIcon,
} from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useConfirm } from "@/components/ui/confirm";
import { activityActions, type ActivityFilters } from "@/actions/activity";
import { extractErrorMessage } from "@/actions/api";
import { organizationsActions } from "@/actions/organizations";
import { useOrgSettings } from "@/actions/hooks/use-settings";

const ACTION_LABELS: Record<string, string> = {
  "contract.created": "created a contract",
  "contract.updated": "updated a contract",
  "contract.status_changed": "changed contract status",
  "contract.deleted": "deleted a contract",
  "contract.clause_updated": "edited a clause",
  "member.invited": "invited a member",
  "member.role_changed": "changed a member's role",
  "member.removed": "removed a member",
  "comment.created": "commented on a contract",
  "approval.assigned": "assigned a reviewer",
  "approval.decided": "decided a review",
  "policy.created": "created a policy",
  "policy.updated": "updated a policy",
  "policy.deleted": "deleted a policy",
  "settings.user_updated": "updated their preferences",
  "settings.org_updated": "updated org defaults",
  "auth.login": "logged in",
  "vault.document_deposited": "deposited a document through the vault API",
  "audit.purged": "purged old activity entries",
};

const PAGE_SIZE = 20;

function describeEntry(entry: { action_type: string; metadata: Record<string, unknown> }) {
  const label = ACTION_LABELS[entry.action_type] || entry.action_type;
  if (entry.action_type === "contract.status_changed" && entry.metadata.new_status) {
    return `${label} to "${entry.metadata.new_status}"`;
  }
  return label;
}

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export function ActivityTab() {
  const queryClient = useQueryClient();
  const { data: org } = useQuery({
    queryKey: ["org", "me"],
    queryFn: organizationsActions.getMyOrg,
  });
  const isAdmin = org?.role === "admin";

  const { data: orgSettings } = useOrgSettings();

  const [page, setPage] = useState(0);
  const [actionType, setActionType] = useState<string>("all");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");

  const filters: ActivityFilters = {
    action_type: actionType === "all" ? undefined : actionType,
    from: fromDate || undefined,
    to: toDate || undefined,
  };

  const { data: feed, isLoading } = useQuery({
    queryKey: ["activity", "feed", page, filters],
    queryFn: () => activityActions.getFeed(page * PAGE_SIZE, PAGE_SIZE, filters),
  });

  const { data: verification, isFetching: isVerifying, refetch: verify } = useQuery({
    queryKey: ["activity", "verify"],
    queryFn: activityActions.verifyChain,
    enabled: false,
  });

  const exportMutation = useMutation({
    mutationFn: () => activityActions.exportCsv(filters),
    onSuccess: (blob) => downloadBlob(blob, "audit-trail.csv"),
    onError: (error) => toast.error(extractErrorMessage(error) || "Export failed"),
  });

  const { confirm: confirmPurge, confirmDialog: purgeDialog } = useConfirm({
    title: "Purge old activity entries?",
    description: `Deletes every entry older than the org's configured retention period (${orgSettings?.retention_days ?? "…"} days). The purge itself is recorded and cannot be undone.`,
    destructive: true,
  });

  const purgeMutation = useMutation({
    mutationFn: () => activityActions.purge(),
    onSuccess: (result) => {
      toast.success(`Purged ${result.purged_count} entr${result.purged_count === 1 ? "y" : "ies"}`);
      queryClient.invalidateQueries({ queryKey: ["activity", "feed"] });
    },
    onError: (error) => toast.error(extractErrorMessage(error) || "Purge failed"),
  });

  const handlePurge = async () => {
    if (!(await confirmPurge())) return;
    purgeMutation.mutate();
  };

  const total = feed?.total ?? 0;
  const hasNextPage = (page + 1) * PAGE_SIZE < total;

  return (
    <div className="p-6 border rounded-xl shadow-island bg-card space-y-4">
      {purgeDialog}
      <div className="flex items-center justify-between flex-wrap gap-2">
        <h3 className="text-lg font-semibold flex items-center gap-2">
          <PulseIcon className="size-5 text-primary" />
          Audit Trail
        </h3>

        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => exportMutation.mutate()}
            disabled={exportMutation.isPending}
            title={!isAdmin ? "Requires admin role" : undefined}
          >
            <DownloadSimpleIcon className="size-3.5 mr-1.5" />
            {exportMutation.isPending ? "Exporting…" : "Export CSV"}
          </Button>

          {isAdmin && (
            <Button
              variant="outline"
              size="sm"
              onClick={handlePurge}
              disabled={purgeMutation.isPending}
              className="text-destructive hover:text-destructive"
            >
              <TrashIcon className="size-3.5 mr-1.5" />
              Purge old entries
            </Button>
          )}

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
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-end gap-3">
        <div>
          <label className="text-xs text-muted-foreground mb-1 block">Action</label>
          <Select
            value={actionType}
            onValueChange={(v) => {
              setActionType(v);
              setPage(0);
            }}
          >
            <SelectTrigger className="w-56">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All actions</SelectItem>
              {Object.keys(ACTION_LABELS).map((type) => (
                <SelectItem key={type} value={type}>
                  {ACTION_LABELS[type]}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div>
          <label className="text-xs text-muted-foreground mb-1 block">From</label>
          <Input
            type="date"
            value={fromDate}
            onChange={(e) => {
              setFromDate(e.target.value);
              setPage(0);
            }}
            className="w-40"
          />
        </div>
        <div>
          <label className="text-xs text-muted-foreground mb-1 block">To</label>
          <Input
            type="date"
            value={toDate}
            onChange={(e) => {
              setToDate(e.target.value);
              setPage(0);
            }}
            className="w-40"
          />
        </div>
      </div>

      {verification && (
        <div
          className={`text-sm px-3 py-2 rounded-lg ${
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

      {!isLoading && feed?.items.length === 0 && (
        <p className="text-sm text-muted-foreground">No matching activity.</p>
      )}

      <div className="space-y-3">
        {feed?.items.map((entry) => (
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

      {total > PAGE_SIZE && (
        <div className="flex items-center justify-between pt-2">
          <span className="text-xs text-muted-foreground">
            {page * PAGE_SIZE + 1}–{Math.min((page + 1) * PAGE_SIZE, total)} of {total}
          </span>
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={page === 0}
              onClick={() => setPage((p) => p - 1)}
            >
              Previous
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={!hasNextPage}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

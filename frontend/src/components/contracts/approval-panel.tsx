import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { CheckCircleIcon, UserCheckIcon, XCircleIcon } from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { useConfirm } from "@/components/ui/confirm";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { approvalsActions } from "@/actions/approvals";
import { organizationsActions } from "@/actions/organizations";
import { extractErrorMessage, getUndecidedCritical } from "@/actions/api";
import { currentUserQueryOptions } from "@/routes/(app)/route";
import { RoundSummary } from "@/components/review/round-summary";

const STATUS_STYLES: Record<string, string> = {
  pending: "bg-amber-500/10 text-amber-700",
  approved: "bg-green-500/10 text-green-700",
  changes_requested: "bg-red-500/10 text-red-700",
  superseded: "bg-gray-500/10 text-gray-700",
};

const STATUS_LABELS: Record<string, string> = {
  pending: "Pending review",
  approved: "Approved",
  changes_requested: "Changes requested",
  superseded: "Superseded by a new version",
};

function AssignReviewerDialog({ contractId }: { contractId: string }) {
  const [open, setOpen] = useState(false);
  const [reviewerId, setReviewerId] = useState<string>("");
  const queryClient = useQueryClient();

  const { data: members } = useQuery({
    queryKey: ["org", "members"],
    queryFn: organizationsActions.getMembers,
    enabled: open,
  });

  const assignMutation = useMutation({
    mutationFn: () => approvalsActions.assign(contractId, reviewerId),
    onSuccess: () => {
      toast.success("Reviewer assigned");
      setOpen(false);
      queryClient.invalidateQueries({ queryKey: ["approval", contractId] });
    },
    onError: (err) => toast.error(extractErrorMessage(err)),
  });

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="outline" size="sm">
          <UserCheckIcon className="size-4 mr-1.5" />
          Assign reviewer
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Assign a reviewer</DialogTitle>
        </DialogHeader>
        <Select value={reviewerId} onValueChange={setReviewerId}>
          <SelectTrigger className="w-full">
            <SelectValue placeholder="Select a team member" />
          </SelectTrigger>
          <SelectContent>
            {members?.map((m) => (
              <SelectItem key={m.user_id} value={m.user_id}>
                {m.full_name || m.email}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <DialogFooter>
          <Button
            onClick={() => assignMutation.mutate()}
            disabled={!reviewerId || assignMutation.isPending}
          >
            Assign
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

interface ApprovalPanelProps {
  contractId: string;
}

export function ApprovalPanel({ contractId }: ApprovalPanelProps) {
  const queryClient = useQueryClient();
  const [comment, setComment] = useState("");

  const { data: currentUser } = useQuery(currentUserQueryOptions);
  const { data: myOrg } = useQuery({ queryKey: ["org", "me"], queryFn: organizationsActions.getMyOrg });
  const canEdit = myOrg?.role === "admin" || myOrg?.role === "editor";

  const { data: approval, isLoading } = useQuery({
    queryKey: ["approval", contractId],
    queryFn: () => approvalsActions.get(contractId),
  });

  const decideMutation = useMutation({
    mutationFn: (status: "approved" | "changes_requested") =>
      approvalsActions.decide(contractId, status, comment.trim() || undefined),
    onSuccess: () => {
      toast.success("Decision recorded");
      setComment("");
      queryClient.invalidateQueries({ queryKey: ["approval", contractId] });
    },
    onError: (err) => {
      // FR-REV-07: the org requires a decision on each critical finding first.
      const undecided = getUndecidedCritical(err);
      if (undecided?.length) {
        toast.error(
          `Decide on ${undecided.length} critical finding${undecided.length > 1 ? "s" : ""} first (Overview tab).`
        );
        return;
      }
      toast.error(extractErrorMessage(err));
    },
  });

  const { confirm, confirmDialog } = useConfirm();

  // a reviewer decides once: after this the approval is no longer pending
  const askDecide = async (status: "approved" | "changes_requested") => {
    const note = comment.trim();
    const ok = await confirm(
      status === "approved"
        ? {
            title: "Approve this contract?",
            description: note
              ? `Your approval and your note are recorded on the contract. You can't change the decision afterwards.`
              : "Your approval is recorded on the contract. You can't change the decision afterwards.",
            confirmLabel: "Approve",
          }
        : {
            title: "Request changes?",
            description: note
              ? "The contract goes back with your note. You can't change the decision afterwards."
              : "The contract goes back without a note, so the author won't know what to change. Add one first if you can.",
            confirmLabel: "Request changes",
          }
    );
    if (ok) decideMutation.mutate(status);
  };

  if (isLoading) return null;

  const isReviewer = approval && currentUser?.id === approval.reviewer_id;
  const canDecide = isReviewer && approval.status === "pending";

  return (
    <div className="p-5 border rounded-xl shadow-island bg-card space-y-3">
      {confirmDialog}
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold">Reviewer sign-off</h3>
          <p className="text-xs text-muted-foreground mt-0.5">
            The assigned reviewer's decision, recorded once per version. It doesn't change the contract's status.
          </p>
        </div>
        <AssignReviewerDialog contractId={contractId} />
      </div>

      {approval ? (
        <div className="space-y-3">
          <span
            className={`inline-flex items-center px-2.5 py-1 rounded-full text-xs font-medium ${STATUS_STYLES[approval.status]}`}
          >
            {STATUS_LABELS[approval.status]}
            {approval.version ? ` · v${approval.version}` : ""}
          </span>
          {approval.status === "superseded" && (
            <p className="text-xs text-muted-foreground">
              v{approval.superseded_by_version} was uploaded after this decision. Assign a reviewer for the new version.
            </p>
          )}
          {approval.comment && (
            <p className="text-sm text-muted-foreground">"{approval.comment}"</p>
          )}

          {canDecide && (
            <div className="space-y-2 pt-2 border-t">
              <Textarea
                value={comment}
                onChange={(e) => setComment(e.target.value)}
                placeholder="Note for the author (optional)"
                className="min-h-[44px]"
              />
              <div className="flex gap-2">
                <Button
                  size="sm"
                  onClick={() => askDecide("approved")}
                  disabled={decideMutation.isPending}
                >
                  <CheckCircleIcon className="size-4 mr-1.5" />
                  Approve
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => askDecide("changes_requested")}
                  disabled={decideMutation.isPending}
                >
                  <XCircleIcon className="size-4 mr-1.5" />
                  Request changes
                </Button>
              </div>
            </div>
          )}
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">No reviewer assigned yet.</p>
      )}
      <RoundSummary contractId={contractId} canEdit={canEdit} />
    </div>
  );
}

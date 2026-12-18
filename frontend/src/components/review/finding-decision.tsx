import { useState } from "react";
import { CircleNotchIcon, WarningCircleIcon, XIcon } from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { extractErrorMessage } from "@/actions/api";
import { DISMISSING, type DecisionKind, type FindingDecision } from "@/actions/review-rounds";
import { useClearDecision, useSetDecision } from "@/actions/hooks/use-review-rounds";

export const DECISION_LABEL: Record<DecisionKind, string> = {
  must_fix: "Must fix",
  acceptable: "Acceptable",
  negotiate: "Negotiate",
  false_positive: "False positive",
};

const DECISION_PILL: Record<DecisionKind, string> = {
  must_fix: "bg-red-500/10 text-red-700",
  negotiate: "bg-amber-500/10 text-amber-700",
  acceptable: "bg-gray-500/10 text-gray-700",
  false_positive: "bg-gray-500/10 text-gray-700",
};

// The decision as a status pill. A dismissing one reads "dismissed by X",
// next to the finding's own (unchanged) severity and verdict (FR-REV-05).
export function DecisionPill({ decision }: { decision: FindingDecision }) {
  const dismissed = DISMISSING.includes(decision.decision);
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium ${DECISION_PILL[decision.decision]}`}
      title={decision.justification ?? undefined}
    >
      {dismissed ? `Dismissed: ${DECISION_LABEL[decision.decision].toLowerCase()}` : DECISION_LABEL[decision.decision]}
    </span>
  );
}

interface FindingDecisionControlProps {
  contractId: string;
  fingerprint: string | undefined;
  decision: FindingDecision | undefined;
  canEdit: boolean;
}

// FR-REV-05: one click for must fix / negotiate; acceptable and false
// positive ask for a reason first. Never changes the finding itself.
export function FindingDecisionControl({ contractId, fingerprint, decision, canEdit }: FindingDecisionControlProps) {
  const setDecision = useSetDecision(contractId);
  const clearDecision = useClearDecision(contractId);
  const [pending, setPending] = useState<DecisionKind | null>(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);

  const disabledReason = !fingerprint
    ? "Run the compliance check again to record decisions on this finding"
    : !canEdit
      ? "Requires Editor role or higher"
      : undefined;

  const submit = (kind: DecisionKind, justification?: string) => {
    if (!fingerprint) return;
    setError(null);
    setDecision.mutate(
      { fingerprint, decision: kind, justification: justification ?? null },
      {
        onSuccess: () => {
          setPending(null);
          setReason("");
        },
        onError: (err) => setError(extractErrorMessage(err)),
      }
    );
  };

  const choose = (kind: DecisionKind) => {
    if (DISMISSING.includes(kind)) {
      setReason(decision?.decision === kind ? decision.justification ?? "" : "");
      setError(null);
      setPending(kind);
    } else {
      submit(kind);
    }
  };

  return (
    <div>
      <h5 className="text-xs font-semibold text-muted-foreground mb-1.5 uppercase">Your decision</h5>
      {decision && (
        <p className="text-xs text-muted-foreground mb-2">
          <DecisionPill decision={decision} />{" "}
          {decision.author_name ? `by ${decision.author_name}` : ""}
          {decision.justification ? `: ${decision.justification}` : ""}
          {decision.carried_from_version ? ` (kept from v${decision.carried_from_version}, same clause text)` : ""}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2" title={disabledReason}>
        {(Object.keys(DECISION_LABEL) as DecisionKind[]).map((kind) => (
          <Button
            key={kind}
            type="button"
            size="sm"
            variant={decision?.decision === kind ? "secondary" : "outline"}
            aria-pressed={decision?.decision === kind}
            disabled={!!disabledReason || setDecision.isPending}
            onClick={() => choose(kind)}
          >
            {setDecision.isPending && setDecision.variables?.decision === kind && (
              <CircleNotchIcon className="size-4 animate-spin" />
            )}
            {DECISION_LABEL[kind]}
          </Button>
        ))}
        {decision && (
          <Button
            type="button"
            size="sm"
            variant="ghost"
            disabled={!!disabledReason || clearDecision.isPending}
            onClick={() => fingerprint && clearDecision.mutate(fingerprint)}
          >
            <XIcon className="size-4" />
            Clear
          </Button>
        )}
      </div>
      {error && !pending && (
        <p className="mt-2 text-xs text-destructive flex items-center gap-1" role="alert">
          <WarningCircleIcon className="size-3.5" />
          {error}
        </p>
      )}
      <p className="mt-1.5 text-xs text-muted-foreground">
        The finding stays as the check reported it; your decision is shown next to it and never sent to the AI.
      </p>

      <Dialog open={pending !== null} onOpenChange={(open) => !open && setPending(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Mark as {pending ? DECISION_LABEL[pending].toLowerCase() : ""}</DialogTitle>
            <DialogDescription>
              Say why. The reason is shown with the finding to everyone on the contract.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-2">
            <Label htmlFor="decision-reason">Reason</Label>
            <Textarea
              id="decision-reason"
              dir="auto"
              rows={3}
              maxLength={1000}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Agreed against a higher salary."
              aria-invalid={!!error}
              aria-describedby={error ? "decision-reason-error" : undefined}
            />
            {error && (
              <p id="decision-reason-error" className="text-xs text-destructive">
                {error}
              </p>
            )}
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setPending(null)}>
              Cancel
            </Button>
            <Button
              onClick={() => pending && submit(pending, reason.trim())}
              disabled={!reason.trim() || setDecision.isPending}
              title={!reason.trim() ? "Give a reason first" : undefined}
            >
              {setDecision.isPending && <CircleNotchIcon className="size-4 animate-spin" />}
              {setDecision.isPending ? "Saving…" : "Record decision"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

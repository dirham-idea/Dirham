import { useState } from "react";
import { toast } from "sonner";
import {
  ArrowsClockwiseIcon,
  CheckCircleIcon,
  CircleNotchIcon,
  ScalesIcon,
  SparkleIcon,
  WarningCircleIcon,
  WarningIcon,
} from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useAiActionsDisabled } from "@/actions/hooks/use-health";
import { useRegenerateClause, useUpdateClause } from "@/actions/hooks/use-contracts";
import { getVersionConflict } from "@/actions/api";
import type { Clause, ComplianceFinding } from "@/actions/contracts";

const SEVERITY_STYLE: Record<string, string> = {
  critical: "bg-red-500/10 text-red-700 border-red-500/20",
  high: "bg-orange-500/10 text-orange-700 border-orange-500/20",
  medium: "bg-yellow-500/10 text-yellow-700 border-yellow-500/20",
  low: "bg-blue-500/10 text-blue-700 border-blue-500/20",
  info: "bg-muted text-muted-foreground border-border",
};

interface CopilotAssistantProps {
  isOpen: boolean;
  onClose: () => void;
  contractId: string;
  contractVersion: number;
  clause: Clause;
  findings: ComplianceFinding[];
  // Whether compliance has ever run for this contract — tells "no
  // findings for this clause" apart from "not analyzed yet" (they read
  // very differently to a reviewer deciding whether to trust the quiet).
  hasBeenAnalyzed: boolean;
  // Drafted from a law template: the template proposes the fix for its own
  // findings, instantly and without the AI (#30).
  fromTemplate?: boolean;
}

export function CopilotAssistant({
  isOpen,
  onClose,
  contractId,
  contractVersion,
  clause,
  findings,
  hasBeenAnalyzed,
  fromTemplate = false,
}: CopilotAssistantProps) {
  const [proposal, setProposal] = useState<{ text: string; rationale: string; addressedFindingIds: string[] } | null>(
    null
  );
  const [conflict, setConflict] = useState<{ currentVersion: number } | null>(null);

  const { disabled: aiDisabled, reason: aiDisabledReason } = useAiActionsDisabled();
  const regenerateMutation = useRegenerateClause();
  const updateClauseMutation = useUpdateClause();

  const clauseText = clause.text || clause.content || "";
  const clauseId = clause.clause_id || "";

  const reset = () => {
    setProposal(null);
    setConflict(null);
  };

  const handleClose = () => {
    reset();
    onClose();
  };

  const handleRegenerate = () => {
    setConflict(null);
    regenerateMutation.mutate(
      { contractId, clauseId },
      {
        onSuccess: (result) => {
          setProposal({
            text: result.text,
            rationale: result.rationale,
            addressedFindingIds: result.addressed_finding_ids,
          });
        },
      }
    );
  };

  const handleDiscard = () => {
    // No request — a discarded proposal is never saved.
    setProposal(null);
  };

  const handleConfirmSave = () => {
    if (!proposal) return;
    updateClauseMutation.mutate(
      { contractId, clauseId, data: { text: proposal.text, expected_version: contractVersion } },
      {
        onSuccess: () => {
          toast.success("Clause updated");
          handleClose();
        },
        onError: (error) => {
          const versionConflict = getVersionConflict(error);
          if (versionConflict) {
            setConflict(versionConflict);
          }
        },
      }
    );
  };

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && handleClose()}>
      <DialogContent className="max-w-2xl max-h-[85vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            {fromTemplate ? <ScalesIcon className="size-5" /> : <SparkleIcon className="size-5 text-primary" />}
            {fromTemplate ? "Corriger la clause" : "Regenerate clause"}
          </DialogTitle>
        </DialogHeader>

        <div className="space-y-4">
          <div>
            <p className="text-xs font-medium text-muted-foreground mb-1.5">
              {clause.heading || "Current text"}
            </p>
            <p className="text-sm whitespace-pre-wrap p-3 rounded-lg bg-muted/50 border" dir="auto">
              {clauseText}
            </p>
          </div>

          <div>
            <p className="text-xs font-medium text-muted-foreground mb-1.5">Findings</p>
            {!hasBeenAnalyzed ? (
              <p className="text-sm text-muted-foreground">Not analyzed yet.</p>
            ) : findings.length === 0 ? (
              <p className="text-sm text-muted-foreground">No findings for this clause.</p>
            ) : (
              <ul className="space-y-2">
                {findings.map((f) => (
                  <li
                    key={f.finding_id}
                    className={`text-sm p-2.5 rounded-lg border ${SEVERITY_STYLE[f.severity] || SEVERITY_STYLE.info}`}
                  >
                    <div className="flex items-center gap-1.5 font-medium">
                      <WarningIcon className="size-3.5 shrink-0" />
                      {/* Only the severity is capitalized: titles keep their own case (French headings). */}
                      <span>
                        <span className="capitalize">{f.severity}</span> · {f.title}
                      </span>
                    </div>
                    <p dir="auto" className="mt-0.5 text-xs opacity-90">{f.description}</p>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {proposal && (
            <div className="space-y-3 pt-2 border-t">
              <div>
                <p className="text-xs font-medium text-muted-foreground mb-1.5">Proposed text</p>
                <p
                  className="text-sm whitespace-pre-wrap p-3 rounded-lg bg-primary/5 border border-primary/20"
                  dir="auto"
                >
                  {proposal.text}
                </p>
              </div>
              <p className="text-xs text-muted-foreground">{proposal.rationale}</p>
              {proposal.addressedFindingIds.length > 0 && (
                <p className="text-xs text-muted-foreground">
                  Addresses: {proposal.addressedFindingIds.join(", ")}
                </p>
              )}
              <p className="text-xs text-muted-foreground">
                Will become v{contractVersion + 1}.
              </p>

              {conflict && (
                <div className="flex items-center gap-2 p-2.5 rounded-lg bg-destructive/10 text-destructive text-xs">
                  <WarningCircleIcon className="size-4 shrink-0" />
                  Someone else saved changes to this contract (now at v{conflict.currentVersion}).
                  Close this dialog and reload before trying again.
                </div>
              )}
            </div>
          )}
        </div>

        <DialogFooter>
          {!proposal ? (
            <Button
              onClick={handleRegenerate}
              disabled={regenerateMutation.isPending || (aiDisabled && !fromTemplate)}
              title={aiDisabled && !fromTemplate ? aiDisabledReason : undefined}
            >
              {regenerateMutation.isPending ? (
                <>
                  <CircleNotchIcon className="size-4 mr-2 animate-spin" />
                  {fromTemplate ? "Correction…" : "Regenerating…"}
                </>
              ) : fromTemplate ? (
                <>
                  <ScalesIcon className="size-4 mr-2" />
                  Corriger depuis le modèle
                </>
              ) : (
                <>
                  <ArrowsClockwiseIcon className="size-4 mr-2" />
                  Regenerate with AI
                </>
              )}
            </Button>
          ) : (
            <>
              <Button variant="outline" onClick={handleDiscard} disabled={updateClauseMutation.isPending}>
                Discard
              </Button>
              <Button onClick={handleConfirmSave} disabled={updateClauseMutation.isPending || !!conflict}>
                {updateClauseMutation.isPending ? (
                  <>
                    <CircleNotchIcon className="size-4 mr-2 animate-spin" />
                    Saving…
                  </>
                ) : (
                  <>
                    <CheckCircleIcon className="size-4 mr-2" />
                    Confirm & save
                  </>
                )}
              </Button>
            </>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

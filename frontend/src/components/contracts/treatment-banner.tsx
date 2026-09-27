import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  ArrowsClockwiseIcon,
  CheckCircleIcon,
  CircleNotchIcon,
  ListChecksIcon,
  ProhibitIcon,
  SealCheckIcon,
  SignatureIcon,
  WarningCircleIcon,
} from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import PolicySelector from "@/components/upload/policy-selector";
import {
  contractActions,
  ContractStatus,
  type ContractDocument,
} from "@/actions/contracts";
import { useTreatmentStatus, useUpdateContractStatus } from "@/actions/hooks/use-contracts";
import { organizationsActions } from "@/actions/organizations";
import { extractErrorMessage } from "@/actions/api";

interface TreatmentBannerProps {
  contractId: string;
  contract: ContractDocument;
}

const STATUS_ACTIONS: {
  target: ContractStatus;
  label: string;
  icon: typeof CheckCircleIcon;
  requiresAdmin?: boolean;
}[] = [
  { target: ContractStatus.UNDER_REVIEW, label: "Submit for review", icon: ListChecksIcon },
  { target: ContractStatus.APPROVED, label: "Approve", icon: SealCheckIcon, requiresAdmin: true },
  { target: ContractStatus.REJECTED, label: "Reject", icon: ProhibitIcon },
  { target: ContractStatus.SIGNED, label: "Mark signed", icon: SignatureIcon },
];

// Mirrors the backend's _ALLOWED_STATUS_TRANSITIONS (app/api/contract.py) —
// the buttons offered here are exactly what the server will accept, so a
// visible action never turns into a surprise 400.
const ALLOWED_FROM: Record<ContractStatus, ContractStatus[]> = {
  [ContractStatus.DRAFT]: [ContractStatus.UNDER_REVIEW],
  [ContractStatus.UNDER_REVIEW]: [ContractStatus.APPROVED, ContractStatus.REJECTED],
  [ContractStatus.APPROVED]: [ContractStatus.SIGNED],
  [ContractStatus.REJECTED]: [ContractStatus.UNDER_REVIEW],
  [ContractStatus.PROCESSING_FAILED]: [],
  [ContractStatus.SIGNED]: [],
};

export function TreatmentBanner({ contractId, contract }: TreatmentBannerProps) {
  const queryClient = useQueryClient();
  const [runningStage, setRunningStage] = useState<"extract" | "select-policies" | "compliance" | null>(
    null
  );
  const [actionError, setActionError] = useState<string | null>(null);

  const { data: treatment, isLoading } = useTreatmentStatus(contractId);
  const { data: org } = useQuery({
    queryKey: ["org", "me"],
    queryFn: organizationsActions.getMyOrg,
  });
  const updateStatusMutation = useUpdateContractStatus();

  const invalidateContract = () => {
    queryClient.invalidateQueries({ queryKey: ["contract", contractId] });
  };

  const runExtraction = async () => {
    setActionError(null);
    setRunningStage("extract");
    try {
      // Fire-and-invalidate: the existing active_job mechanism (see
      // contracts.$id.tsx) picks this up on the next contract refetch and
      // takes over the full processing screen with live progress — no
      // separate progress UI needed here.
      await contractActions.startExtraction(contractId);
      invalidateContract();
    } catch (err) {
      setActionError(extractErrorMessage(err));
    } finally {
      setRunningStage(null);
    }
  };

  const runCompliance = async (policyIds: string[]) => {
    setActionError(null);
    setRunningStage("compliance");
    try {
      await contractActions.startComplianceCheck(contractId, policyIds);
      invalidateContract();
    } catch (err) {
      setActionError(extractErrorMessage(err));
    } finally {
      setRunningStage(null);
    }
  };

  const { confirm, confirmDialog } = useConfirm({
    title: "Change contract status?",
    description: "This is recorded on the contract's activity log.",
  });

  const handleStatusAction = async (target: ContractStatus) => {
    if (!(await confirm())) return;
    updateStatusMutation.mutate(
      { id: contractId, status: target, expected_version: contract.version },
      {
        onSuccess: () => toast.success(`Status changed to ${target.replace("_", " ")}`),
      }
    );
  };

  if (isLoading || !treatment) return null;

  const isAdmin = org?.role === "admin";
  const canEdit = org?.role === "admin" || org?.role === "editor";
  const allowedTargets = ALLOWED_FROM[contract.status] || [];

  return (
    <div className="space-y-3">
      {confirmDialog}

      {/* Run-treatment banner — hidden once fully treated, since there's
          nothing left to run (a stale re-run still shows via next_action). */}
      {!treatment.treated && (
        <div className="flex items-center justify-between gap-3 p-4 rounded-xl border bg-card shadow-island">
          <div className="flex items-center gap-2 text-sm">
            {treatment.extraction.status === "failed" || treatment.compliance.status === "failed" ? (
              <>
                <WarningCircleIcon className="size-5 text-destructive shrink-0" />
                <span>
                  {treatment.extraction.status === "failed"
                    ? treatment.extraction.error || "Clause extraction failed."
                    : treatment.compliance.error || "Compliance check failed."}
                </span>
              </>
            ) : (
              <>
                <ListChecksIcon className="size-5 text-muted-foreground shrink-0" />
                <span className="text-muted-foreground">
                  {treatment.next_action === "compliance_check" || treatment.next_action === "retry_compliance"
                    ? "Clauses extracted. Run the compliance check next."
                    : "This contract hasn't been treated yet."}
                </span>
              </>
            )}
          </div>

          {(treatment.next_action === "extract_clauses" || treatment.next_action === "retry_extraction") && (
            <Button size="sm" onClick={runExtraction} disabled={runningStage === "extract"}>
              {runningStage === "extract" ? (
                <CircleNotchIcon className="size-4 mr-1.5 animate-spin" />
              ) : (
                <ArrowsClockwiseIcon className="size-4 mr-1.5" />
              )}
              {treatment.next_action === "retry_extraction" ? "Retry extraction" : "Run treatment"}
            </Button>
          )}

          {(treatment.next_action === "compliance_check" || treatment.next_action === "retry_compliance") &&
            !contract.clauses?.length && (
              <span className="text-xs text-muted-foreground">No clauses to check.</span>
            )}

          {(treatment.next_action === "compliance_check" || treatment.next_action === "retry_compliance") &&
            !!contract.clauses?.length &&
            runningStage !== "select-policies" && (
              <Button size="sm" onClick={() => setRunningStage("select-policies")}>
                <ArrowsClockwiseIcon className="size-4 mr-1.5" />
                {treatment.next_action === "retry_compliance" ? "Retry compliance check" : "Check compliance"}
              </Button>
            )}
        </div>
      )}

      {runningStage === "select-policies" && (
        <div className="p-4 rounded-xl border bg-card shadow-island">
          <PolicySelector
            onContinue={(policyIds) => {
              runCompliance(policyIds);
            }}
          />
        </div>
      )}

      {actionError && (
        <div className="flex items-center gap-2 p-3 rounded-lg bg-destructive/10 text-destructive text-sm">
          <WarningCircleIcon className="size-4 shrink-0" />
          {actionError}
        </div>
      )}

      {/* Status actions — always visible so the decision is discoverable,
          each disabled with a reason rather than hidden (PRD FR-UI-05). */}
      <div className="flex flex-wrap items-center gap-2">
        {STATUS_ACTIONS.filter((a) => allowedTargets.includes(a.target)).map((action) => {
          const roleOk = action.requiresAdmin ? isAdmin : canEdit;
          const disabledReason = !roleOk
            ? action.requiresAdmin
              ? "Approving requires the Admin role"
              : "Requires Editor role or higher"
            : undefined;
          const Icon = action.icon;
          return (
            <Button
              key={action.target}
              variant="outline"
              size="sm"
              disabled={!roleOk || updateStatusMutation.isPending}
              title={disabledReason}
              onClick={() => handleStatusAction(action.target)}
            >
              <Icon className="size-4 mr-1.5" />
              {action.label}
            </Button>
          );
        })}
      </div>
    </div>
  );
}

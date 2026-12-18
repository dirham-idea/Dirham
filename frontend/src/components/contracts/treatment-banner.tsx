import { useState, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  ArrowsClockwiseIcon,
  CheckCircleIcon,
  CircleDashedIcon,
  CircleNotchIcon,
  DownloadSimpleIcon,
  ListChecksIcon,
  ProhibitIcon,
  SealCheckIcon,
  SignatureIcon,
  UploadSimpleIcon,
  WarningCircleIcon,
} from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { useConfirm, type ConfirmOptions } from "@/components/ui/confirm";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import PolicySelector from "@/components/upload/policy-selector";
import { SignaturePad } from "@/components/contracts/signature-pad";
import { UploadVersionDialog } from "@/components/contracts/upload-version-dialog";
import {
  contractActions,
  ContractStatus,
  type ContractDocument,
  type StageState,
  type StageStatusValue,
} from "@/actions/contracts";
import { invalidateContract as refreshContract, useTreatmentStatus, useUpdateContractStatus } from "@/actions/hooks/use-contracts";
import { organizationsActions } from "@/actions/organizations";
import { currentUserQueryOptions } from "@/routes/(app)/route";
import { extractErrorMessage } from "@/actions/api";

// DESIGN.md's canonical status-pill recipe (inline-flex … rounded-full …
// text-xs font-medium, -500/10 background + -700 text, icon + label —
// never color alone) applied to pipeline StageStatus rather than
// ContractStatus, which getStatusColor/getStatusLabel don't cover.
const STAGE_PILL: Record<
  StageStatusValue,
  { label: string; className: string; icon: typeof CheckCircleIcon }
> = {
  pending: { label: "Not started", className: "bg-gray-500/10 text-gray-700", icon: CircleDashedIcon },
  running: { label: "Running", className: "bg-blue-500/10 text-blue-700", icon: CircleNotchIcon },
  done: { label: "Done", className: "bg-green-500/10 text-green-700", icon: CheckCircleIcon },
  failed: { label: "Stopped", className: "bg-orange-500/10 text-orange-700", icon: WarningCircleIcon },
  stale: { label: "Needs re-run", className: "bg-amber-500/10 text-amber-700", icon: ArrowsClockwiseIcon },
};

function StagePill({ label, stage }: { label: string; stage: StageState }) {
  const pill = STAGE_PILL[stage.status];
  const Icon = pill.icon;
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium ${pill.className}`}
    >
      <Icon className={`size-3.5 ${stage.status === "running" ? "animate-spin" : ""}`} />
      {label}: {pill.label}
    </span>
  );
}

interface TreatmentBannerProps {
  contractId: string;
  contract: ContractDocument;
  /** Shown at the right end of the action row (e.g. "Ask AI"). */
  trailing?: ReactNode;
  /** Leave out the re-run row when only the check is stale after an edit
   * (the page shows its own re-check there). */
  hideStaleRecheck?: boolean;
}

const STATUS_ACTIONS: {
  target: ContractStatus;
  label: string;
  icon: typeof CheckCircleIcon;
  requiresAdmin?: boolean;
}[] = [
  { target: ContractStatus.UNDER_REVIEW, label: "Submit for review", icon: ListChecksIcon },
  { target: ContractStatus.APPROVED, label: "Mark approved", icon: SealCheckIcon, requiresAdmin: true },
  { target: ContractStatus.REJECTED, label: "Mark rejected", icon: ProhibitIcon },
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

// What each move means, worded from ALLOWED_FROM so the dialog never
// promises a way back the server doesn't offer.
const STATUS_CONFIRM: Partial<Record<ContractStatus, Partial<ConfirmOptions>>> = {
  [ContractStatus.UNDER_REVIEW]: {
    title: "Submit this contract for review?",
    description: "It moves to Under review, where an admin can approve or reject it. The change is recorded in the activity log.",
    confirmLabel: "Submit for review",
  },
  [ContractStatus.APPROVED]: {
    title: "Approve this contract?",
    description: "It moves to Approved and can then be signed. An approval can't be withdrawn. The change is recorded in the activity log.",
    confirmLabel: "Approve",
  },
  [ContractStatus.REJECTED]: {
    title: "Reject this contract?",
    description: "It moves to Rejected. It can be submitted for review again once it has been changed. The change is recorded in the activity log.",
    confirmLabel: "Reject",
    destructive: true,
  },
};

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

// FR-COMP-09: governing law, parties' countries and place of performance,
// as the backend counts them for coverage.
function contractJurisdictionCodes(contract: ContractDocument): string[] {
  const v = contract.jurisdictions?.values;
  if (!v) return [];
  const out: string[] = [];
  const add = (c: string | null | undefined) => {
    if (c && !out.includes(c)) out.push(c);
  };
  if (v.governing_law?.status === "found") add(v.governing_law.value);
  if (v.parties?.status === "found") (v.parties.value ?? []).forEach((p) => add(p.country));
  if (v.place_of_performance?.status === "found") add(v.place_of_performance.value);
  return out;
}

export function TreatmentBanner({ contractId, contract, trailing, hideStaleRecheck = false }: TreatmentBannerProps) {
  const queryClient = useQueryClient();
  const [runningStage, setRunningStage] = useState<"extract" | "select-policies" | "compliance" | null>(
    null
  );
  const [actionError, setActionError] = useState<string | null>(null);
  const [signingOpen, setSigningOpen] = useState(false);
  const [signatureDataUrl, setSignatureDataUrl] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  const [versionOpen, setVersionOpen] = useState(false);

  const { data: treatment, isLoading } = useTreatmentStatus(contractId);
  const { data: org } = useQuery({
    queryKey: ["org", "me"],
    queryFn: organizationsActions.getMyOrg,
  });
  const { data: currentUser } = useQuery(currentUserQueryOptions);
  const updateStatusMutation = useUpdateContractStatus();

  const invalidateContract = () => {
    refreshContract(queryClient, contractId);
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
    // FR-SIGN-01: signing needs a captured signature, not a bare confirm —
    // opens its own dialog instead of the generic one.
    if (target === ContractStatus.SIGNED) {
      setSignatureDataUrl(null);
      setSigningOpen(true);
      return;
    }
    if (!(await confirm(STATUS_CONFIRM[target] ?? {}))) return;
    updateStatusMutation.mutate(
      { id: contractId, status: target, expected_version: contract.version },
      {
        onSuccess: () => toast.success(`Status changed to ${target.replace("_", " ")}`),
      }
    );
  };

  const handleSign = () => {
    if (!signatureDataUrl) return;
    updateStatusMutation.mutate(
      {
        id: contractId,
        status: ContractStatus.SIGNED,
        expected_version: contract.version,
        signature_image: signatureDataUrl,
      },
      {
        onSuccess: () => {
          toast.success("Contract signed");
          setSigningOpen(false);
        },
      }
    );
  };

  const handleExportPdf = async () => {
    setExporting(true);
    try {
      const blob = await contractActions.exportPdf(contractId);
      downloadBlob(blob, `${contract.file_name}.pdf`);
    } catch (err) {
      toast.error(extractErrorMessage(err) || "Export failed");
    } finally {
      setExporting(false);
    }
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
      {!treatment.treated &&
        !(
          hideStaleRecheck &&
          treatment.extraction.status === "done" &&
          (treatment.compliance.status === "stale" || treatment.compliance.status === "failed")
        ) && (
        <div className="flex flex-wrap items-center justify-between gap-3 p-4 rounded-xl border bg-card shadow-island">
          <div className="flex flex-wrap items-center gap-2">
            <StagePill label="Extraction" stage={treatment.extraction} />
            <StagePill label="Compliance" stage={treatment.compliance} />
            {(treatment.extraction.status === "failed" || treatment.compliance.status === "failed") && (
              <span className="text-sm text-muted-foreground">
                {treatment.extraction.status === "failed"
                  ? treatment.extraction.error
                  : treatment.compliance.error}
              </span>
            )}
          </div>

          {(treatment.next_action === "extract_clauses" || treatment.next_action === "retry_extraction") && (
            <Button size="sm" onClick={runExtraction} disabled={runningStage === "extract"}>
              {runningStage === "extract" ? (
                <CircleNotchIcon className="size-4 mr-1.5 animate-spin" />
              ) : (
                <ArrowsClockwiseIcon className="size-4 mr-1.5" />
              )}
              {treatment.next_action === "retry_extraction" ? "Resume extraction" : "Start extraction"}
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
                {treatment.next_action === "retry_compliance" ? "Resume compliance check" : "Start compliance check"}
              </Button>
            )}
        </div>
      )}

      {runningStage === "select-policies" && (
        <div className="p-4 rounded-xl border bg-card shadow-island">
          <PolicySelector
            jurisdictions={contractJurisdictionCodes(contract)}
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
        {allowedTargets.length > 0 && (
          <span className="text-xs text-muted-foreground me-1">Contract status</span>
        )}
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

        {/* FR-REV-01: the counterparty's next version goes into this
            contract. Never on a signed one: changes after signature are
            amendments. */}
        <Button
          variant="outline"
          size="sm"
          disabled={!canEdit || contract.status === ContractStatus.SIGNED}
          title={
            !canEdit
              ? "Requires Editor role or higher"
              : contract.status === ContractStatus.SIGNED
                ? "A signed contract can't get a new version: record changes as an amendment"
                : undefined
          }
          onClick={() => setVersionOpen(true)}
        >
          <UploadSimpleIcon className="size-4 mr-1.5" />
          Upload new version
        </Button>

        {/* FR-SIGN-02: available regardless of status — an unsigned
            contract exports without a signature block, a signed one
            includes it. */}
        <Button variant="outline" size="sm" onClick={handleExportPdf} disabled={exporting}>
          {exporting ? (
            <CircleNotchIcon className="size-4 mr-1.5 animate-spin" />
          ) : (
            <DownloadSimpleIcon className="size-4 mr-1.5" />
          )}
          Export PDF
        </Button>
        {trailing && <div className="ms-auto">{trailing}</div>}
      </div>

      <UploadVersionDialog
        contractId={contractId}
        currentVersion={contract.version}
        open={versionOpen}
        onOpenChange={setVersionOpen}
      />

      <Dialog open={signingOpen} onOpenChange={setSigningOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Sign this contract</DialogTitle>
          </DialogHeader>
          <SignaturePad
            defaultName={currentUser?.full_name || ""}
            onChange={setSignatureDataUrl}
          />
          <DialogFooter>
            <Button variant="outline" onClick={() => setSigningOpen(false)}>
              Cancel
            </Button>
            <Button
              onClick={handleSign}
              disabled={!signatureDataUrl || updateStatusMutation.isPending}
            >
              {updateStatusMutation.isPending ? "Signing…" : "Sign"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

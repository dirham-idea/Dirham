import { useHeader } from "@/stores/header";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import { AnimatePresence } from "motion/react";
import { BrainIcon, CheckCircleIcon, FileMagnifyingGlassIcon, ListChecksIcon, ShieldCheckIcon, UploadSimpleIcon } from "@phosphor-icons/react";
import UploadDropzone from "@/components/upload/upload-dropzone";
import ScanDocumentPages from "@/components/upload/scan-document-pages";
import ContractProcessingStepper from "@/components/upload/contract-processing-stepper";
import ContractProcessingStage from "@/components/upload/contract-processing-stage";
import ContractProcessingComplete from "@/components/upload/contract-processing-complete";
import ClauseDisplay from "@/components/upload/clauses-display";
import PolicySelector from "@/components/upload/policy-selector";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import UploadProgress from "@/components/upload/upload-progress";
import { contractActions } from "@/actions/contracts";
import { extractErrorMessage } from "@/actions/api";
import { toast } from "sonner";
import {
  SEGMENTATION_CHECKLIST,
  COMPLIANCE_CHECKLIST,
  SEGMENTATION_TIPS,
  COMPLIANCE_TIPS,
} from "@/lib/processing-steps";

export const Route = createFileRoute("/(app)/contracts/create/upload")({
  validateSearch: (search: Record<string, unknown>): { mode?: "scan" } => ({
    mode: search.mode === "scan" ? "scan" : undefined,
  }),
  component: RouteComponent,
});

type UploadStep =
  | "upload"
  | "uploading"
  | "segmentation"
  | "no-clauses"
  | "select-policies"
  | "compliance"
  | "complete";

const steps = [
  {
    id: "upload",
    label: "Upload",
    title: "Contract File Upload",
    icon: UploadSimpleIcon,
  },
  {
    id: "segmentation",
    label: "AI Segmentation",
    title: "Segmenting Contract and reading clauses",
    icon: BrainIcon,
  },
  {
    id: "select-policies",
    label: "Policies",
    title: "Choose which policies to check against",
    icon: ListChecksIcon,
  },
  {
    id: "compliance",
    label: "Compliance Check",
    title: "Checking for Compliance and matching with policies",
    icon: ShieldCheckIcon,
  },
  {
    id: "complete",
    label: "Completion",
    title: null,
    icon: CheckCircleIcon,
  },
];

function RouteComponent() {
  const navigate = useNavigate();
  const { mode } = Route.useSearch();
  const [dragActive, setDragActive] = useState(false);
  const [currentStep, setCurrentStep] = useState<UploadStep>("upload");
  const [progress, setProgress] = useState(0);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [contractId, setContractId] = useState<string | null>(null);
  const [contractData, setContractData] = useState<any>(null);
  const [clausesData, setClausesData] = useState<any>(null);
  const [complianceData, setComplianceData] = useState<any>(null);
  // real bytes sent while the file is on its way (XMLHttpRequest progress)
  const [sending, setSending] = useState<{ file: File; loaded: number; total: number } | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const { confirm, confirmDialog } = useConfirm({
    title: "Cancel the upload?",
    description: "The file stops uploading and nothing is saved. It stays selected, so you can upload it again.",
    confirmLabel: "Cancel upload",
    cancelLabel: "Keep uploading",
    destructive: true,
  });

  const cancelUpload = async () => {
    if (await confirm()) abortRef.current?.abort();
  };

  // leaving the page mid-upload loses the file: let the browser ask first
  useEffect(() => {
    if (currentStep !== "uploading") return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [currentStep]);

  // abandon an upload still in flight if the page unmounts
  useEffect(() => () => abortRef.current?.abort(), []);

  // Update header based on current step
  const currentStepLabel = steps.find((s) => s.id === currentStep)?.title;

  useHeader("Create Contract", 0);
  useHeader(currentStepLabel || null, 1);

  const handleFilesSelected = (files: File[]) => {
    setSelectedFiles(files);
    setError(null);
  };

  const handleRemoveFile = (index: number) => {
    setSelectedFiles((prev) => prev.filter((_, i) => i !== index));
  };

  const handleUpload = async () => {
    if (selectedFiles.length === 0) {
      toast.error("Please select at least one file");
      setError("Please select at least one file");
      return;
    }

    await startUploadProcess(selectedFiles);
  };

  const startUploadProcess = async (files: File[]) => {
    if (files.length === 0) return;

    setError(null);

    try {
      // Step 1: Upload the file, showing the bytes the browser has sent
      const file = files[0];
      const controller = new AbortController();
      abortRef.current = controller;
      setSending({ file, loaded: 0, total: file.size });
      setCurrentStep("uploading");
      setProgress(0);

      const formData = new FormData();
      formData.append("file", file);

      const uploadedContract = await contractActions.uploadContract(formData, undefined, undefined, {
        signal: controller.signal,
        onProgress: ({ loaded, total }) => {
          setSending({ file, loaded, total });
          setProgress((loaded / total) * 100);
        },
      });
      abortRef.current = null;
      setSending(null);
      setCurrentStep("segmentation");
      setProgress(0);

      const contractId = uploadedContract._id || null;

      if (!contractId) {
        throw new Error(
          "No contract ID returned from server. Response: " +
            JSON.stringify(uploadedContract)
        );
      }

      setContractId(contractId);
      setContractData(uploadedContract);
      setProgress(0);

      // Step 2: Extract clauses — a real background job, so drive the
      // progress bar off its actual reported progress instead of guessing.
      const extraction = await contractActions.extractClauses(
        contractId,
        (update) => setProgress(update.progress)
      );
      console.log("Clauses response:", extraction);
      setClausesData(extraction.clauses);
      setProgress(100);

      // The AI read the document and found zero clauses — that's a real,
      // expected outcome (blank/garbled scan, non-contract document), not a
      // crash. Stop here and show it as its own status instead of racing
      // ahead into a compliance check that has nothing to check.
      if (!extraction.clauses || extraction.clauses.length === 0) {
        setCurrentStep("no-clauses");
        setProgress(100);
        return;
      }

      // Wait a bit before letting the user pick policies
      await new Promise((resolve) => setTimeout(resolve, 500));

      // Step 3: Let the user choose which saved policies to check against
      setCurrentStep("select-policies");
      setProgress(0);
    } catch (err) {
      abortRef.current = null;
      setSending(null);
      if (err instanceof DOMException && err.name === "AbortError") {
        toast("Upload cancelled");
        setCurrentStep("upload");
        setProgress(0);
        return;
      }
      console.error("Upload error:", err);
      const errorMessage = extractErrorMessage(err);
      toast.error(errorMessage);
      setError(errorMessage);
      setCurrentStep("upload");
      setProgress(0);
    }
  };

  const handleRunComplianceCheck = async (policyIds: string[]) => {
    if (!contractId) return;

    try {
      setCurrentStep("compliance");
      setProgress(0);

      const complianceResult = await contractActions.complianceCheck(
        contractId,
        (update) => setProgress(update.progress),
        policyIds
      );
      console.log("Compliance response:", complianceResult);
      setComplianceData(complianceResult);
      setProgress(100);

      // Wait a bit before showing complete
      await new Promise((resolve) => setTimeout(resolve, 500));

      setCurrentStep("complete");
      setProgress(100);
    } catch (err) {
      console.error("Compliance check error:", err);
      const errorMessage = extractErrorMessage(err);
      toast.error(errorMessage);
      setError(errorMessage);
      setCurrentStep("select-policies");
      setProgress(0);
    }
  };

  return (
    <div className="space-y-6">
      {confirmDialog}
      {/* Progress Steps */}
      <AnimatePresence mode="wait">
        {currentStep !== "upload" && (
          <ContractProcessingStepper
            steps={steps}
            currentStep={currentStep === "uploading" ? "upload" : currentStep}
            progress={progress}
          />
        )}
      </AnimatePresence>

      {/* Error Message */}
      {error && (
        <div className="p-4 border border-destructive/50 bg-destructive/10 rounded-xl text-sm text-destructive">
          {error}
        </div>
      )}

      {/* Main Content */}
      <AnimatePresence mode="wait">
        {currentStep === "upload" && mode === "scan" && (
          <ScanDocumentPages
            key="scan"
            autoOpenCamera
            onReady={(pdfFile) => {
              setSelectedFiles([pdfFile]);
              startUploadProcess([pdfFile]);
            }}
          />
        )}

        {currentStep === "upload" && mode !== "scan" && (
          <div key="upload">
            <UploadDropzone
              onFilesSelected={handleFilesSelected}
              dragActive={dragActive}
              onDragStateChange={setDragActive}
              selectedFiles={selectedFiles}
              onRemoveFile={handleRemoveFile}
            />
            {selectedFiles.length > 0 && (
              <div className="flex items-center justify-end gap-3 mt-6">
                <Button
                  variant="outline"
                  onClick={() => {
                    setSelectedFiles([]);
                    setError(null);
                  }}
                >
                  Clear
                </Button>
                <Button onClick={handleUpload} size="lg">
                  Upload & Process
                </Button>
              </div>
            )}
          </div>
        )}

        {currentStep === "uploading" && sending && (
          <UploadProgress
            key="uploading"
            file={sending.file}
            loaded={sending.loaded}
            total={sending.total}
            onCancel={cancelUpload}
          />
        )}

        {currentStep === "segmentation" && (
          <ContractProcessingStage
            key="segmentation"
            icon={BrainIcon}
            title="Segmenting Contract and reading clauses"
            checklist={SEGMENTATION_CHECKLIST}
            tips={SEGMENTATION_TIPS}
            progress={progress}
          />
        )}

        {currentStep === "select-policies" && (
          <div key="select-policies" className="space-y-4">
            {clausesData && Array.isArray(clausesData) && (
              <ClauseDisplay clauses={clausesData} />
            )}
            <PolicySelector onContinue={handleRunComplianceCheck} />
          </div>
        )}

        {currentStep === "no-clauses" && (
          <div
            key="no-clauses"
            className="flex items-center justify-center min-h-[65vh]"
          >
            <div className="text-center max-w-lg p-6 w-full">
              <div className="size-24 mx-auto mb-6 rounded-full bg-amber-500/10 flex items-center justify-center">
                <FileMagnifyingGlassIcon className="size-12 text-amber-600" />
              </div>
              <h2 className="text-2xl font-title font-bold mb-2">
                No clauses found in this document
              </h2>
              <p className="text-muted-foreground mb-8">
                The AI read through the full text of{" "}
                {contractData?.file_name
                  ? `"${contractData.file_name}"`
                  : "your document"}{" "}
                but couldn't find any contract clauses to extract. This
                usually means the scan came out blank or unreadable, or the
                document isn't actually a contract.
              </p>
              <div className="flex flex-col gap-3 max-w-md mx-auto">
                <Button
                  size="lg"
                  className="w-full"
                  onClick={() => {
                    setCurrentStep("upload");
                    setSelectedFiles([]);
                    setProgress(0);
                    setContractId(null);
                    setContractData(null);
                    setClausesData(null);
                    setError(null);
                  }}
                >
                  <UploadSimpleIcon className="size-4" />
                  Try Another Document
                </Button>
                <Button
                  size="lg"
                  variant="ghost"
                  className="w-full"
                  onClick={() => navigate({ to: "/contracts" })}
                >
                  Go to Contracts
                </Button>
              </div>
            </div>
          </div>
        )}

        {currentStep === "compliance" && (
          <ContractProcessingStage
            key="compliance"
            icon={ShieldCheckIcon}
            title="Compliance Check"
            checklist={COMPLIANCE_CHECKLIST}
            tips={COMPLIANCE_TIPS}
            progress={progress}
          >
            {clausesData && Array.isArray(clausesData) && (
              <ClauseDisplay clauses={clausesData} />
            )}
          </ContractProcessingStage>
        )}

        {currentStep === "complete" && (
          <ContractProcessingComplete
            key="complete"
            contractId={contractId}
            contractData={contractData}
            clausesData={clausesData}
            complianceData={complianceData}
            onViewContract={() =>
              contractId && navigate({ to: `/contracts/${contractId}` })
            }
            onUploadAnother={() => {
              setCurrentStep("upload");
              setSelectedFiles([]);
              setProgress(0);
              setContractId(null);
              setContractData(null);
              setClausesData(null);
              setComplianceData(null);
            }}
            onGoToContracts={() => navigate({ to: "/contracts" })}
          />
        )}
      </AnimatePresence>
    </div>
  );
}

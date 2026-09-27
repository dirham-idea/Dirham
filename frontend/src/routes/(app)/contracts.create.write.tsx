import { useHeader } from "@/stores/header";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useState, useRef, useEffect, useMemo } from "react";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import { CaretRightIcon, CheckCircleIcon, FileMagnifyingGlassIcon, ListChecksIcon, MagnifyingGlassPlusIcon, PencilLineIcon, ShieldCheckIcon } from "@phosphor-icons/react";
import { mockTemplates, getTemplateContent } from "@/lib/mocks";
import type { ClauseSuggestion } from "@/lib/mocks";
import { suggestionsActions } from "@/actions/suggestions";
import { MetadataForm } from "@/components/editor/metadata-form";
import { TextEditor } from "@/components/editor/text-editor";
import { ClauseSuggestions } from "@/components/editor/clause-suggestions";
import { TemplateDialog } from "@/components/editor/template-dialog";
import { AnimatePresence, motion } from "motion/react";
import { contractActions } from "@/actions/contracts";
import { jobsActions } from "@/actions/jobs";
import ContractProcessingStepper from "@/components/upload/contract-processing-stepper";
import ContractProcessingStage from "@/components/upload/contract-processing-stage";
import ContractProcessingComplete from "@/components/upload/contract-processing-complete";
import ClauseDisplay from "@/components/upload/clauses-display";
import PolicySelector from "@/components/upload/policy-selector";
import { debounce } from "@/lib/utils";
import { toast } from "sonner";
import { loadDraft, saveDraft, updateDraft, clearDraft } from "@/lib/draft-storage";
import type { JobUpdate } from "@/actions/jobs";
import {
  SEGMENTATION_CHECKLIST,
  SEGMENTATION_TIPS,
  COMPLIANCE_CHECKLIST,
  COMPLIANCE_TIPS,
} from "@/lib/processing-steps";

export const Route = createFileRoute("/(app)/contracts/create/write")({
  component: RouteComponent,
});

interface DraftMetadata {
  title: string;
  category: string;
}

type ProcessingStep =
  | "draft"
  | "segmentation"
  | "no-clauses"
  | "select-policies"
  | "compliance"
  | "complete";

const processingSteps = [
  {
    id: "draft",
    label: "Draft",
    title: "Writing Contract",
    icon: PencilLineIcon,
  },
  {
    id: "segmentation",
    label: "AI Segmentation",
    title: "Segmenting Contract and reading clauses",
    icon: MagnifyingGlassPlusIcon,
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


const toUiSuggestion = (
  s: { title: string; action: string; tags: { name: string }[]; body: string },
  key: string
): ClauseSuggestion => ({
  id: key,
  title: s.title,
  type: s.action,
  content: s.body,
  tags: s.tags.map((t) => t.name),
});

function RouteComponent() {
  const navigate = useNavigate();
  const [currentStep, setCurrentStep] = useState<ProcessingStep>("draft");
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [contractId, setContractId] = useState<string | null>(null);
  const [contractData, setContractData] = useState<any>(null);
  const [clausesData, setClausesData] = useState<any>(null);
  const [complianceData, setComplianceData] = useState<any>(null);

  const [metadata, setMetadata] = useState<DraftMetadata>(
    () => loadDraft()?.metadata ?? { title: "", category: "" }
  );
  const [content, setContent] = useState(() => loadDraft()?.content ?? "");
  const [isTemplateDialogOpen, setIsTemplateDialogOpen] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const [showSuggestions, setShowSuggestions] = useState(true);

  // Suggestions stream in progressively rather than arriving as one batch —
  // see suggestionsActions.streamSuggestions. isSuggesting stays true for
  // the whole stream so ClauseSuggestions keeps its "Generating..." row
  // visible above whatever has already arrived. Restored from the saved
  // draft (if any) so an HMR/browser reload doesn't throw away an
  // already-generated batch and force a fresh (slow) regeneration.
  const [suggestions, setSuggestions] = useState<ClauseSuggestion[]>(
    () => loadDraft()?.suggestions ?? []
  );
  const [suggestionsParagraph, setSuggestionsParagraph] = useState<string | undefined>(
    () => loadDraft()?.suggestionsParagraph
  );
  const [isSuggesting, setIsSuggesting] = useState(false);
  const [insertedSuggestionIds, setInsertedSuggestionIds] = useState<Set<string>>(
    () => new Set(loadDraft()?.insertedSuggestionIds ?? [])
  );
  // Skips the very first run of the auto-fetch effect below — content
  // restored from a saved draft hasn't actually changed, so it shouldn't
  // trigger a brand new suggestions generation on mount.
  const skipNextAutoFetch = useRef(true);

  // Notify once on mount if a previous draft was restored from localStorage
  // — skipped when there's an in-flight pipeline job to resume instead,
  // since that gets its own (more specific) transition straight back into
  // the segmentation/compliance screen rather than a generic draft toast.
  useEffect(() => {
    const draft = loadDraft();
    if (
      draft &&
      !draft.activeStep &&
      (draft.content.trim() || draft.metadata.title.trim())
    ) {
      toast.info("Restored your unsaved draft");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Autosave the draft to localStorage, debounced. Suggestions are
  // persisted alongside content/metadata so an HMR/browser reload doesn't
  // throw away an already-generated batch and force a fresh (slow)
  // regeneration for content that hasn't actually changed.
  const debouncedSaveDraft = useMemo(
    () =>
      debounce(
        (
          c: string,
          m: DraftMetadata,
          s: ClauseSuggestion[],
          p: string | undefined,
          inserted: Set<string>
        ) => {
          if (c.trim() || m.title.trim()) {
            saveDraft({
              content: c,
              metadata: m,
              suggestions: s,
              suggestionsParagraph: p,
              insertedSuggestionIds: Array.from(inserted),
            });
          }
        },
        1000
      ),
    []
  );

  useEffect(() => {
    if (currentStep === "draft") {
      debouncedSaveDraft(content, metadata, suggestions, suggestionsParagraph, insertedSuggestionIds);
    }
  }, [content, metadata, suggestions, suggestionsParagraph, insertedSuggestionIds, currentStep, debouncedSaveDraft]);

  // The processing card below already shows the full descriptive title
  // (e.g. "Segmenting Contract and reading clauses") — the top bar only
  // needs the short step label so the two don't repeat the same sentence.
  const currentStepLabel = processingSteps.find(
    (s) => s.id === currentStep
  )?.label;

  useHeader("Drafting a new contract");
  useHeader(currentStep === "draft" ? null : currentStepLabel || null, 1);

  const { confirmDialog, confirm } = useConfirm({
    title: "Load Template?",
    description:
      "This will replace your current draft. Are you sure you want to continue?",
    destructive: false,
  });

  const runSuggestionsStream = async (content: string, query?: string) => {
    setIsSuggesting(true);
    setSuggestions([]);
    setSuggestionsParagraph(undefined);
    try {
      let index = 0;
      for await (const item of suggestionsActions.streamSuggestions(content, query)) {
        if (item.type === "paragraph") {
          setSuggestionsParagraph(item.text);
        } else if (item.type === "suggestion") {
          const suggestion = toUiSuggestion(item.suggestion, `${index++}-${item.suggestion.title}`);
          setSuggestions((prev) => [...prev, suggestion]);
        } else {
          // Provider-side failure (PRD FR-AI-04) — surface it instead of
          // silently ending the stream or crashing on a missing `.suggestion`.
          toast.error(item.message);
        }
      }
    } catch (error) {
      console.error("Failed to fetch suggestions:", error);
      toast.error("Failed to fetch AI suggestions");
    } finally {
      setIsSuggesting(false);
    }
  };

  // Create a debounced function to fetch suggestions
  const debouncedFetchSuggestions = useMemo(
    () =>
      debounce((content: string) => {
        // Cap at 8000 chars (comfortably covers a full single-sitting
        // contract draft) rather than 1200, which silently prevented
        // auto-suggestions from ever firing on any realistic contract.
        if (content.trim() && currentStep === "draft" && content.length < 8000) {
          runSuggestionsStream(content);
        }
      }, 15000),
    [currentStep]
  );

  // Trigger debounced suggestions when content changes
  useEffect(() => {
    if (skipNextAutoFetch.current) {
      skipNextAutoFetch.current = false;
      return;
    }
    debouncedFetchSuggestions(content);
  }, [content, debouncedFetchSuggestions]);

  const ensureBlankLineBefore = (text: string, pos: number) => {
    if (pos === 0) return "";
    const before = text.slice(0, pos);
    if (before.endsWith("\n\n")) return "";
    if (before.endsWith("\n")) return "\n";
    return "\n\n";
  };

  const ensureBlankLineAfter = (text: string, pos: number) => {
    if (pos === text.length) return "";
    const after = text.slice(pos);
    if (after.startsWith("\n\n")) return "";
    if (after.startsWith("\n")) return "\n";
    return "\n\n";
  };

  const applyContentChange = (
    newContent: string,
    cursorPos: number,
    el: HTMLTextAreaElement | null
  ) => {
    setContent(newContent);
    requestAnimationFrame(() => {
      if (!el) return;
      el.focus();
      el.setSelectionRange(cursorPos, cursorPos);
    });
  };

  const handleInsertClause = (clause: ClauseSuggestion) => {
    if (insertedSuggestionIds.has(clause.id)) return;

    const el = textareaRef.current;
    // Browsers preserve a textarea's selection even after it loses focus
    // (e.g. clicking a suggestion button steals focus, but
    // el.selectionStart/End still reflect where the cursor/selection was
    // left in the text).
    const start = el ? el.selectionStart : content.length;
    const end = el ? el.selectionEnd : content.length;
    const hasSelection = end > start;

    if (clause.type === "remove") {
      // Nothing to insert for a removal — it only makes sense applied to
      // text the writer has actually selected.
      if (!hasSelection) {
        toast.info("Select the clause you want to remove, then click Remove Clause");
        return;
      }
      const newContent = content.slice(0, start) + content.slice(end);
      applyContentChange(newContent, start, el);
      setInsertedSuggestionIds((prev) => new Set(prev).add(clause.id));
      return;
    }

    if (
      (clause.type === "modify" || clause.type === "clarify" || clause.type === "strengthen") &&
      hasSelection
    ) {
      // Replace the writer's selected (existing) text with the improved
      // version, rather than inserting alongside it.
      const newContent = content.slice(0, start) + clause.content + content.slice(end);
      applyContentChange(newContent, start + clause.content.length, el);
      setInsertedSuggestionIds((prev) => new Set(prev).add(clause.id));
      return;
    }

    // "add", or a modify/clarify/strengthen suggestion with nothing
    // selected to replace — insert cleanly at the cursor.
    const insertText =
      ensureBlankLineBefore(content, start) +
      clause.content +
      ensureBlankLineAfter(content, end);
    const newContent = content.slice(0, start) + insertText + content.slice(end);
    applyContentChange(newContent, start + insertText.length, el);
    setInsertedSuggestionIds((prev) => new Set(prev).add(clause.id));
  };

  const handleLoadTemplate = async (templateId: string) => {
    const template = mockTemplates.find((t) => t.id === templateId);
    if (!template) return;

    // Check if there's existing content that will be replaced
    const hasContent =
      content.trim().length > 0 || metadata.title.trim().length > 0;

    if (hasContent) {
      const confirmed = await confirm();
      if (!confirmed) {
        return;
      }
    }

    setMetadata({
      title: template.name,
      category: template.category,
    });

    const templateContent = getTemplateContent(templateId);
    setContent(templateContent);
    setIsTemplateDialogOpen(false);
  };

  // Runs (or resumes) the AI Segmentation step. Persists contractId +
  // activeJobId to the draft as soon as the job is enqueued — not after it
  // finishes — so if the user navigates away mid-job, the next mount can
  // reconnect to the SAME job instead of losing track of it and starting a
  // duplicate one.
  const runExtraction = async (contractId: string, resumeJobId?: string) => {
    setCurrentStep("segmentation");
    setProgress(0);
    updateDraft({ contractId, activeStep: "segmentation", activeJobId: resumeJobId });

    const onUpdate = (update: JobUpdate) => setProgress(update.progress);

    const extraction = resumeJobId
      ? await jobsActions.resumeJob<{ clauses: unknown[] }>(resumeJobId, onUpdate)
      : await jobsActions.runJob<{ clauses: unknown[] }>(
          `/contract/${contractId}/extract-clauses`,
          onUpdate,
          (jobId) => updateDraft({ activeJobId: jobId })
        );

    setClausesData(extraction.clauses);
    updateDraft({ clausesData: extraction.clauses });
    return extraction;
  };

  // Same resumable pattern for the Compliance Check step. policyIds only
  // matters when starting a fresh job — a resumed job already has whatever
  // scope it was created with.
  const runCompliance = async (
    contractId: string,
    resumeJobId?: string,
    policyIds?: string[]
  ) => {
    setCurrentStep("compliance");
    setProgress(0);
    updateDraft({ activeStep: "compliance", activeJobId: resumeJobId });

    const onUpdate = (update: JobUpdate) => setProgress(update.progress);

    const complianceResult = resumeJobId
      ? await jobsActions.resumeJob(resumeJobId, onUpdate)
      : await jobsActions.runJob(
          `/contract/${contractId}/compliance-check`,
          onUpdate,
          (jobId) => updateDraft({ activeJobId: jobId }),
          { policy_ids: policyIds && policyIds.length > 0 ? policyIds : null }
        );

    setComplianceData(complianceResult);
    updateDraft({ complianceData: complianceResult });
    return complianceResult;
  };

  // On mount, reconnect to whatever pipeline job was in flight when the user
  // last left this page — the job itself kept running server-side the whole
  // time regardless, only the UI needs to catch back up.
  useEffect(() => {
    const draft = loadDraft();
    if (!draft?.contractId || !draft.activeStep) return;

    setContractId(draft.contractId);
    setContractData(draft.contractData ?? null);
    if (draft.clausesData) setClausesData(draft.clausesData);
    if (draft.complianceData) setComplianceData(draft.complianceData);
    toast.info("Resuming contract processing...");

    (async () => {
      try {
        if (draft.activeStep === "segmentation") {
          const extraction = await runExtraction(
            draft.contractId!,
            draft.activeJobId
          );
          // Same zero-clause stop as handleContinue — don't resume into a
          // compliance check that has nothing to check.
          if (!extraction.clauses || extraction.clauses.length === 0) {
            setCurrentStep("no-clauses");
            setProgress(100);
            updateDraft({ activeStep: undefined, activeJobId: undefined });
            return;
          }
          // Same pause as handleContinue — let the user pick policies
          // rather than auto-continuing into an unscoped compliance check.
          setCurrentStep("select-policies");
          setProgress(0);
          updateDraft({ activeStep: undefined, activeJobId: undefined });
          return;
        } else if (draft.activeStep === "compliance") {
          await runCompliance(draft.contractId!, draft.activeJobId);
        }
        setCurrentStep("complete");
        setProgress(100);
        clearDraft();
      } catch (err) {
        console.error("Error resuming processing:", err);
        const errorMessage =
          err instanceof Error ? err.message : "Resuming failed. Please try again.";
        toast.error(errorMessage);
        setError(errorMessage);
        setCurrentStep("draft");
        setProgress(0);
        updateDraft({ activeStep: undefined, activeJobId: undefined });
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleContinue = async () => {
    if (!content.trim()) {
      toast.error("Please write some contract content before continuing");
      setError("Please write some contract content before continuing");
      return;
    }

    setError(null);

    try {
      // Step 1: Upload content — still a plain fast request, no job needed.
      const fileName = metadata.title
        ? `${metadata.title.replace(/[^a-zA-Z0-9]/g, "_")}.txt`
        : "draft_contract.txt";

      const uploadedContract = await contractActions.uploadContractContent(
        content,
        fileName,
        metadata.category
      );

      const contractId = uploadedContract._id || null;

      if (!contractId) {
        throw new Error(
          "No contract ID returned from server. Response: " +
            JSON.stringify(uploadedContract)
        );
      }

      setContractId(contractId);
      setContractData(uploadedContract);
      updateDraft({ contractId, contractData: uploadedContract });

      // Steps 2 & 3: AI Segmentation, then Compliance Check — both durable
      // background jobs. The progress bar reflects the worker's actual
      // reported progress (SSE), not a guessed timer.
      const extraction = await runExtraction(contractId);

      // The AI read the text and found zero clauses — a real, expected
      // outcome (e.g. free-form notes rather than a contract), not a crash.
      // Stop here on its own status instead of racing ahead into a
      // compliance check that has nothing to check (which would just fail
      // the job and show a scary "Processing Stopped" error screen).
      if (!extraction.clauses || extraction.clauses.length === 0) {
        setCurrentStep("no-clauses");
        setProgress(100);
        updateDraft({ activeStep: undefined, activeJobId: undefined });
        return;
      }

      // Wait a bit before letting the user pick policies
      await new Promise((resolve) => setTimeout(resolve, 500));

      // Step 3: Let the user choose which saved policies to check against.
      // Clear activeStep so a reload while sitting on this step doesn't
      // make the resume effect below re-run extraction from scratch.
      setCurrentStep("select-policies");
      setProgress(0);
      updateDraft({ activeStep: undefined, activeJobId: undefined });
    } catch (err) {
      console.error("Processing error:", err);
      const errorMessage =
        err instanceof Error
          ? err.message
          : "An error occurred during processing. Please try again.";
      toast.error(errorMessage);
      setError(errorMessage);
      setCurrentStep("draft");
      setProgress(0);
      updateDraft({ activeStep: undefined, activeJobId: undefined });
    }
  };

  const handleRunComplianceCheck = async (policyIds: string[]) => {
    if (!contractId) return;

    try {
      await runCompliance(contractId, undefined, policyIds);

      setCurrentStep("complete");
      setProgress(100);
      clearDraft();
    } catch (err) {
      console.error("Compliance check error:", err);
      const errorMessage =
        err instanceof Error
          ? err.message
          : "An error occurred during the compliance check. Please try again.";
      toast.error(errorMessage);
      setError(errorMessage);
      setCurrentStep("select-policies");
      setProgress(0);
    }
  };

  const handleAskAI = (query: string) => {
    runSuggestionsStream(content, query);
    setCurrentStep("draft");
    setProgress(0);
  };

  if (currentStep !== "draft") {
    return (
      <div className="space-y-6">
        {/* Progress Steps */}
        <AnimatePresence mode="wait">
          <ContractProcessingStepper
            steps={processingSteps}
            currentStep={currentStep}
            progress={progress}
          />
        </AnimatePresence>

        {/* Error Message */}
        {error && (
          <div className="p-4 border border-destructive/50 bg-destructive/10 rounded-xl text-sm text-destructive">
            {error}
          </div>
        )}

        {/* Processing Stages */}
        <AnimatePresence mode="wait">
          {currentStep === "segmentation" && (
            <ContractProcessingStage
              key="segmentation"
              icon={MagnifyingGlassPlusIcon}
              title="Segmenting Contract and reading clauses"
              progress={progress}
              checklist={SEGMENTATION_CHECKLIST}
              tips={SEGMENTATION_TIPS}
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

          {currentStep === "compliance" && (
            <ContractProcessingStage
              key="compliance"
              icon={ShieldCheckIcon}
              title="Checking Compliance"
              progress={progress}
              checklist={COMPLIANCE_CHECKLIST}
              tips={COMPLIANCE_TIPS}
            >
              {clausesData && Array.isArray(clausesData) && (
                <ClauseDisplay clauses={clausesData} />
              )}
            </ContractProcessingStage>
          )}

          {currentStep === "no-clauses" && (
            <div
              key="no-clauses"
              className="flex items-center justify-center min-h-[65vh]"
            >
              <div className="text-center max-w-lg p-6 w-full">
                <div className="size-24 mx-auto mb-6 rounded-full bg-amber-500/10 flex items-center justify-center">
                  <FileMagnifyingGlassIcon
                    className="size-12 text-amber-600"
                  />
                </div>
                <h2 className="text-2xl font-title font-bold mb-2">
                  This contract doesn't have any clauses
                </h2>
                <p className="text-muted-foreground mb-8">
                  The AI read through your full text
                  {contractData?.file_name
                    ? ` ("${contractData.file_name}")`
                    : ""}
                  {" "}but couldn't find any contract clauses in it. This
                  usually means the text isn't structured as a contract —
                  you can go back, edit it, and run the check again.
                </p>
                <div className="flex flex-col gap-3 max-w-md mx-auto">
                  <Button
                    size="lg"
                    className="w-full"
                    onClick={() => {
                      setCurrentStep("draft");
                      setProgress(0);
                      setContractId(null);
                      setContractData(null);
                      setClausesData(null);
                      setError(null);
                      updateDraft({
                        activeStep: undefined,
                        activeJobId: undefined,
                      });
                    }}
                  >
                    <PencilLineIcon className="size-4" />
                    Back to Editor
                  </Button>
                  <Button
                    size="lg"
                    variant="ghost"
                    className="w-full"
                    onClick={() => {
                      clearDraft();
                      navigate({ to: "/contracts" });
                    }}
                  >
                    Go to Contracts
                  </Button>
                </div>
              </div>
            </div>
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
                clearDraft();
                setCurrentStep("draft");
                setContent("");
                setMetadata({ title: "", category: "" });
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

  return (
    <motion.div
      className="grid gap-4 h-[calc(95vh-5rem)]"
      style={{
        gridTemplateColumns:
          content.length > 0 && showSuggestions ? "5fr 3fr" : "1fr",
      }}
      transition={{ duration: 0.3, ease: "easeInOut" }}
      layout
    >
      {/* Main Editor */}
      <motion.div className="space-y-4" layout>
        {/* Error Message */}
        {error && (
          <div className="p-4 border border-destructive/50 bg-destructive/10 rounded-xl text-sm text-destructive">
            {error}
          </div>
        )}

        <MetadataForm
          metadata={metadata}
          onMetadataChange={setMetadata}
          showSuggestions={showSuggestions && content.length > 0}
          onShowSuggestionsChange={setShowSuggestions}
          onTemplatesClick={() => setIsTemplateDialogOpen(true)}
        />

        <TextEditor
          content={content}
          onContentChange={setContent}
          textareaRef={textareaRef}
        />

        {/* Compliance & Actions */}
        <div className="flex items-center justify-end gap-2">
          <Button
            variant="outline"
            onClick={() => navigate({ to: "/contracts/create" })}
          >
            Cancel
          </Button>
          <Button
            variant="default"
            onClick={handleContinue}
            disabled={!content.trim()}
          >
            Continue <CaretRightIcon className="size-4" />
          </Button>
        </div>
      </motion.div>

      {/* AI Suggestions Panel */}
      <AnimatePresence mode="popLayout">
        {content.length > 0 && showSuggestions && (
          <motion.div
            layout
            key="clause-suggestions"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="max-h-[calc(95vh-4rem)]"
          >
            <ClauseSuggestions
              suggestions={suggestions}
              insertedIds={insertedSuggestionIds}
              paragraph={suggestionsParagraph}
              onInsertClause={handleInsertClause}
              onAskAI={handleAskAI}
              isLoading={isSuggesting}
            />
          </motion.div>
        )}
      </AnimatePresence>

      {/* Template Dialog */}
      <TemplateDialog
        isOpen={isTemplateDialogOpen}
        onOpenChange={setIsTemplateDialogOpen}
        onSelectTemplate={handleLoadTemplate}
      />

      {/* Confirm Dialog */}
      {confirmDialog}
    </motion.div>
  );
}

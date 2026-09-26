import { useHeader } from "@/stores/header";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useState, useRef, useEffect, useMemo } from "react";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";
import {
  ChevronRightIcon,
  BrainIcon,
  ShieldCheckIcon,
  ListChecksIcon,
  CheckCircle2Icon,
} from "lucide-react";
import { mockTemplates, getTemplateContent } from "@/lib/mocks";
import type { ClauseSuggestion } from "@/lib/mocks";
import { suggestionsActions } from "@/actions/suggestions";
import { MetadataForm } from "@/components/editor/metadata-form";
import { TextEditor } from "@/components/editor/text-editor";
import { ClauseSuggestions } from "@/components/editor/clause-suggestions";
import { TemplateDialog } from "@/components/editor/template-dialog";
import { AnimatePresence, motion } from "motion/react";
import { contractActions } from "@/actions/contracts";
import ContractProcessingStepper from "@/components/upload/contract-processing-stepper";
import ContractProcessingStage from "@/components/upload/contract-processing-stage";
import ContractProcessingComplete from "@/components/upload/contract-processing-complete";
import ClauseDisplay from "@/components/upload/clauses-display";
import PolicySelector from "@/components/upload/policy-selector";
import { debounce } from "@/lib/utils";
import { toast } from "sonner";
import { loadDraft, saveDraft, clearDraft } from "@/lib/draft-storage";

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
  | "select-policies"
  | "compliance"
  | "complete";

const processingSteps = [
  {
    id: "draft",
    label: "Draft",
    title: "Writing Contract",
    icon: ChevronRightIcon,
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
    icon: CheckCircle2Icon,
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

  // Notify once on mount if a previous draft was restored from localStorage.
  useEffect(() => {
    const draft = loadDraft();
    if (draft && (draft.content.trim() || draft.metadata.title.trim())) {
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

  const currentStepLabel = processingSteps.find(
    (s) => s.id === currentStep
  )?.title;

  useHeader("Drafting a new contract");
  useHeader(currentStepLabel || null, 1);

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
        } else {
          const suggestion = toUiSuggestion(item.suggestion, `${index++}-${item.suggestion.title}`);
          setSuggestions((prev) => [...prev, suggestion]);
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

  const handleContinue = async () => {
    if (!content.trim()) {
      toast.error("Please write some contract content before continuing");
      setError("Please write some contract content before continuing");
      return;
    }

    setError(null);

    try {
      // Step 1: Upload content
      setCurrentStep("segmentation");
      setProgress(20);

      const fileName = metadata.title
        ? `${metadata.title.replace(/[^a-zA-Z0-9]/g, "_")}.txt`
        : "draft_contract.txt";

      const uploadedContract = await contractActions.uploadContractContent(
        content,
        fileName,
        metadata.category
      );
      console.log("Upload response:", uploadedContract);

      const contractId = uploadedContract._id || null;

      if (!contractId) {
        throw new Error(
          "No contract ID returned from server. Response: " +
            JSON.stringify(uploadedContract)
        );
      }

      setContractId(contractId);
      setContractData(uploadedContract);
      setProgress(30);

      // Feature flag: Extract clauses
      setProgress(50);
      const clauses = await contractActions.extractClauses(contractId);
      console.log("Clauses response:", clauses);
      setClausesData(clauses);
      setProgress(100);

      // Wait a bit before letting the user pick policies
      await new Promise((resolve) => setTimeout(resolve, 500));

      // Step 3: Let the user choose which saved policies to check against
      setCurrentStep("select-policies");
      setProgress(0);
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
    }
  };

  const handleRunComplianceCheck = async (policyIds: string[]) => {
    if (!contractId) return;

    try {
      setCurrentStep("compliance");
      setProgress(30);

      const complianceResult = await contractActions.complianceCheck(
        contractId,
        policyIds
      );
      console.log("Compliance response:", complianceResult);
      setComplianceData(complianceResult);
      setProgress(100);

      // Wait a bit before showing complete
      await new Promise((resolve) => setTimeout(resolve, 500));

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
              icon={BrainIcon}
              title="Segmenting Contract and reading clauses"
              description="AI is analyzing your written contract..."
              progress={progress}
              animationType="rotate"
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
              title="Compliance Check"
              description="Verifying legal and policies compliance..."
              progress={progress}
              animationType="scale"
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
            Continue <ChevronRightIcon className="size-4" />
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

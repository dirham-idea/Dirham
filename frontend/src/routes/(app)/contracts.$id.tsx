import { useHeader } from "@/stores/header";
import { createFileRoute, Link, useSearch } from "@tanstack/react-router";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { contractActions, ContractStatus, findingsForClause } from "@/actions/contracts";
import { getVersionConflict, type VersionConflict } from "@/actions/api";
import { ConflictResolutionPanel } from "@/components/editor/conflict-resolution-panel";
import { useUpdateContract } from "@/actions/hooks/use-contracts";
import { jobsActions } from "@/actions/jobs";
import {
  SEGMENTATION_CHECKLIST,
  SEGMENTATION_TIPS,
  COMPLIANCE_CHECKLIST,
  COMPLIANCE_TIPS,
} from "@/lib/processing-steps";
import ContractProcessingStage from "@/components/upload/contract-processing-stage";
import { ArrowCounterClockwiseIcon, ChatCircleTextIcon, CircleNotchIcon, FileTextIcon, ListBulletsIcon, MagnifyingGlassIcon, MagnifyingGlassPlusIcon, ShieldCheckIcon, WarningCircleIcon } from "@phosphor-icons/react";
import { useState, useRef, useEffect, useMemo } from "react";
import { Tabs, useTabs, TabContent } from "@/components/ui/tabs";
import { CollabTextEditor, type CollabEditorHandle } from "@/components/editor/collab-text-editor";
import { MetadataForm } from "@/components/editor/metadata-form";
import { ClauseSuggestions } from "@/components/editor/clause-suggestions";
import { TemplateDialog } from "@/components/editor/template-dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { AnimatePresence, motion } from "motion/react";
import type { ClauseSuggestion } from "@/lib/mocks";
import { getTemplateContent } from "@/lib/mocks";
import { debounce } from "@/lib/utils";
import { ClauseList } from "@/components/contracts/clause-list";
import { OverviewContent } from "@/components/contracts/overview-content";
import { CopilotAssistant } from "@/components/contracts/copilot-assistant";
import { CommentsPanel } from "@/components/contracts/comments-panel";
import { ApprovalPanel } from "@/components/contracts/approval-panel";
import { ContractActivity } from "@/components/contracts/contract-activity";
import { ContractVersions } from "@/components/contracts/contract-versions";
import { PresenceBanner } from "@/components/contracts/presence-banner";
import { TreatmentBanner } from "@/components/contracts/treatment-banner";
import { ContractLaw } from "@/components/contracts/contract-law";
import { OwnerRequirements } from "@/components/review/owner-requirements";
import { ContractJurisdictions } from "@/components/contracts/contract-jurisdictions";
import { ContractRounds } from "@/components/review/contract-rounds";
import { organizationsActions } from "@/actions/organizations";
import type { Clause } from "@/actions/contracts";
import {
  suggestionsActions,
  type ClauseSuggestion as APIClauseSuggestion,
} from "@/actions/suggestions";
import { useAiActionsDisabled } from "@/actions/hooks/use-health";
import { currentUserQueryOptions } from "@/routes/(app)/route";
import { toast } from "sonner";

export const Route = createFileRoute("/(app)/contracts/$id")({
  component: RouteComponent,
});

// Convert API suggestion format to UI format
const convertSuggestionToUI = (
  apiSuggestion: APIClauseSuggestion,
  index: number
): ClauseSuggestion => {
  return {
    id: `suggestion-${index}`,
    title: apiSuggestion.title,
    type: apiSuggestion.action || "add",
    content: apiSuggestion.body,
    tags: apiSuggestion.tags.map((tag) => tag.name),
  };
};

// Fetch AI-powered suggestions from the API
const fetchSuggestions = async (
  content: string,
  query?: string
): Promise<{ suggestions: ClauseSuggestion[]; paragraph?: string }> => {
  console.log(`Analyzing ${content.length} characters for suggestions...`);
  if (query) {
    console.log(`Query: ${query}`);
  }

  try {
    const result = await suggestionsActions.generateSuggestions(content, query);

    // Convert API format to UI format
    const suggestions = result.suggestions.map((suggestion, index) =>
      convertSuggestionToUI(suggestion, index)
    );

    return {
      suggestions,
      paragraph: result.paragraph,
    };
  } catch (error) {
    console.error("Failed to fetch AI suggestions:", error);
    // Fallback to empty array on error
    return { suggestions: [] };
  }
};

interface DraftMetadata {
  title: string;
  category: string;
}

function RouteComponent() {
  const { id } = Route.useParams();
  const queryClient = useQueryClient();

  const {
    data: contract,
    isLoading,
    error,
    refetch,
  } = useQuery({
    queryKey: ["contract", id],
    queryFn: () => contractActions.getContract(id),
  });

  const { disabled: aiDisabled, reason: aiDisabledReason } = useAiActionsDisabled();

  // The (app) layout's beforeLoad already ensures this is cached before any
  // child route renders, so this is synchronous in practice — no loading
  // branch needed before handing an identity to the collab room's awareness.
  const { data: currentUser } = useQuery(currentUserQueryOptions);
  const collaborator = useMemo(
    () => (currentUser ? { id: currentUser.id, name: currentUser.full_name } : { id: "me", name: "You" }),
    [currentUser]
  );

  // Live progress for the contract's in-flight pipeline job (if any) — the
  // contract query's own active_job.progress is just a snapshot from when
  // the page loaded, so it's re-streamed here for real-time updates.
  const [liveProgress, setLiveProgress] = useState(0);
  const watchedJobId = useRef<string | null>(null);

  useEffect(() => {
    const job = contract?.active_job;
    if (!job || watchedJobId.current === job.job_id) return;

    watchedJobId.current = job.job_id;
    setLiveProgress(job.progress);

    (async () => {
      try {
        await jobsActions.resumeJob(job.job_id, (update) =>
          setLiveProgress(update.progress)
        );
      } catch {
        // Job failed — surfaced via the refetched contract's own status
        // (rejected) rather than a separate error path here.
      } finally {
        watchedJobId.current = null;
        queryClient.invalidateQueries({ queryKey: ["contract", id] });
      }
    })();
  }, [contract?.active_job, id, queryClient]);

  const [metadata, setMetadata] = useState<DraftMetadata>({
    title: "",
    category: "",
  });
  const [content, setContent] = useState("");
  const [isTemplateDialogOpen, setIsTemplateDialogOpen] = useState(false);
  const [showSuggestions, setShowSuggestions] = useState(true);
  const editorRef = useRef<CollabEditorHandle | null>(null);

  // Copilot Assistant State
  const [isCopilotOpen, setIsCopilotOpen] = useState(false);
  const [selectedClause, setSelectedClause] = useState<Clause | null>(null);
  const [versionConflict, setVersionConflict] = useState<VersionConflict | null>(null);
  const [insertedSuggestionIds, setInsertedSuggestionIds] = useState<Set<string>>(new Set());
  const [clauseSearch, setClauseSearch] = useState("");
  // Set when a risk finding's "Affected Clauses" is clicked from the
  // Overview tab (FR-UI-03) — jumps to and rings the target clause.
  const [highlightClauseId, setHighlightClauseId] = useState<string | null>(null);
  // Set when an Activity entry's "v{N}" link is clicked (#47 follow-up) —
  // jumps to and rings that version's row in the Versions tab.
  const [highlightVersion, setHighlightVersion] = useState<number | null>(null);

  const { data: myOrg } = useQuery({ queryKey: ["org", "me"], queryFn: organizationsActions.getMyOrg });

  const { activeTab, setActiveTab } = useTabs({
    tabs: [
      { id: "overview", label: "Overview" },
      { id: "clauses", label: "Clauses" },
      { id: "law", label: "Law" },
      { id: "comments", label: "Comments" },
      { id: "activity", label: "Activity" },
      { id: "versions", label: "Versions" },
      { id: "rounds", label: "Rounds" },
      { id: "edit", label: "Edit" },
    ],
    defaultTab: "overview",
  });
  // The Law tab's selected article lives in the URL (?article=) like the tab,
  // so a finding's citation can link straight to it.
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const lawArticle = (useSearch as any)({ strict: false, select: (s: Record<string, unknown>) => s.article }) as
    | string
    | undefined;
  const openLawArticle = (articleId: string | undefined) => setActiveTab("law", { article: articleId });

  // Mutation for fetching suggestions
  const suggestionsMutation = useMutation({
    mutationFn: ({ content, query }: { content: string; query?: string }) =>
      fetchSuggestions(content, query),
    onError: (error) => {
      console.error("Failed to fetch suggestions:", error);
      toast.error("Failed to fetch AI suggestions");
    },
  });

  // Mutation for updating contract
  const updateContractMutation = useUpdateContract();

  // Retries whichever stage crashed for a PROCESSING_FAILED contract, then
  // refetches so the newly-enqueued job's active_job is picked up and the
  // live processing screen takes over.
  const retryMutation = useMutation({
    mutationFn: () => contractActions.retryProcessing(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["contract", id] });
    },
    onError: (error) => {
      console.error("Failed to retry processing:", error);
      toast.error("Failed to restart processing");
    },
  });

  // Create a debounced function to fetch suggestions
  const debouncedFetchSuggestions = useMemo(
    () =>
      debounce((content: string, mutate: typeof suggestionsMutation.mutate) => {
        // Same 8000-char cap as the write flow (contracts.create.write.tsx)
        // — this used to cap at 1200, so AI suggestions silently stopped
        // firing on any contract past a short first paragraph.
        if (content.trim() && content.length < 8000) {
          mutate({ content });
        }
      }, 15000),
    [] // Empty dependency array - function is created only once
  );

  // Initialize metadata and content from contract data
  useEffect(() => {
    if (contract) {
      setMetadata({
        title: contract.file_name || "",
        category: contract.category || "",
      });
      setContent(contract.content || "");
    }
  }, [contract]);

  // Trigger debounced suggestions when content changes — skipped while the
  // LLM is known to be unreachable (PRD FR-AI-05), instead of firing a
  // request that will just fail.
  useEffect(() => {
    if (aiDisabled) return;
    debouncedFetchSuggestions(content, suggestionsMutation.mutate);
  }, [content, debouncedFetchSuggestions, suggestionsMutation.mutate, aiDisabled]);

  const handleInsertClause = (clause: ClauseSuggestion) => {
    if (insertedSuggestionIds.has(clause.id)) return;

    const editor = editorRef.current;
    const hasSelection = editor?.hasSelection() ?? false;

    // Remove has no body to insert — it only makes sense against a
    // selected clause, so without one there's nothing to act on.
    if (clause.type === "remove") {
      if (!hasSelection) {
        toast.error("Select the clause you want to remove first");
        return;
      }
      editor?.removeSelection();
      setInsertedSuggestionIds((prev) => new Set(prev).add(clause.id));
      return;
    }

    // Modify/clarify/strengthen replace whatever's selected. With nothing
    // selected (and for "add") it falls back to inserting as new text —
    // matching the hint shown under each suggestion in the AI panel.
    if (hasSelection && clause.type !== "add") {
      editor?.replaceSelection(clause.content);
      setInsertedSuggestionIds((prev) => new Set(prev).add(clause.id));
      return;
    }

    editor?.appendText(clause.content);
    setInsertedSuggestionIds((prev) => new Set(prev).add(clause.id));
  };

  // Risk finding → clause deep link (FR-UI-03): jump to the Clauses tab and
  // ring the target clause. The scroll itself happens in the effect below,
  // once the tab switch has actually rendered ClauseList.
  const handleNavigateToClause = (clauseId: string) => {
    setActiveTab("clauses");
    setHighlightClauseId(clauseId);
  };

  useEffect(() => {
    if (activeTab !== "clauses" || !highlightClauseId) return;
    const el = document.getElementById(`clause-${highlightClauseId}`);
    el?.scrollIntoView({ behavior: "smooth", block: "center" });
    const timer = setTimeout(() => setHighlightClauseId(null), 2500);
    return () => clearTimeout(timer);
  }, [activeTab, highlightClauseId]);

  const handleViewVersion = (version: number) => {
    setActiveTab("versions");
    setHighlightVersion(version);
  };

  useEffect(() => {
    if (activeTab !== "versions" || highlightVersion === null) return;
    const el = document.getElementById(`version-${highlightVersion}`);
    el?.scrollIntoView({ behavior: "smooth", block: "center" });
    const timer = setTimeout(() => setHighlightVersion(null), 2500);
    return () => clearTimeout(timer);
  }, [activeTab, highlightVersion]);

  const handleAskAI = (query: string) => {
    suggestionsMutation.mutate({ content, query });
  };

  const saveContent = async (expectedVersion?: number) => {
    if (!id) return;

    try {
      await updateContractMutation.mutateAsync({
        id,
        data: {
          content,
          name: metadata.title,
          category: metadata.category,
          expected_version: expectedVersion,
        },
      });

      toast.success("Contract updated successfully");
      setVersionConflict(null);
      setActiveTab("overview");
    } catch (error) {
      // #81: a save can hit a fresh conflict even on retry (someone saved
      // again in the meantime) — re-show the panel with the newer state
      // rather than assuming one retry always resolves it.
      const conflict = getVersionConflict(error);
      if (conflict) {
        // FR-COL-07 (#85): while live in the collaborative room, everyone's
        // edits already merged through the CRDT before either side ever
        // saves — a stale `expected_version` here just means someone
        // else's checkpoint landed first, not a real divergence. If the
        // content the server just told us is current is identical to what
        // we're about to save, retry once against that version instead of
        // showing the reload-vs-keep-mine panel. A genuine offline/
        // reconnect divergence (content actually differs) still falls
        // through to the panel below.
        if (conflict.currentContent === content) {
          return saveContent(conflict.currentVersion);
        }
        setVersionConflict(conflict);
        return;
      }
      console.error("Failed to save changes:", error);
      // Error toast is already handled by the mutation's onError
    }
  };

  const handleSaveChanges = () => {
    if (!content.trim()) return;
    return saveContent(contract?.version);
  };

  // #81: overwrite the other person's save with this tab's draft, now that
  // the conflict panel has surfaced what it would be overwriting — saves
  // against the version the server told us is current in the 409.
  const handleKeepMine = () => {
    if (!versionConflict) return;
    return saveContent(versionConflict.currentVersion);
  };

  // #81: discard this tab's unsaved draft and load the server's current
  // content instead. The contract-refresh effect (see the useEffect
  // syncing metadata/content from `contract`) re-syncs local state once
  // this refetch lands.
  const handleKeepTheirs = () => {
    setVersionConflict(null);
    queryClient.invalidateQueries({ queryKey: ["contract", id] });
  };

  const handleRegenerateClause = (clause: Clause) => {
    setSelectedClause(clause);
    setIsCopilotOpen(true);
  };

  useHeader(contract?.file_name || "Contract Details");

  if (isLoading) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <div className="text-center">
          <CircleNotchIcon className="size-8 animate-spin mx-auto mb-4 text-primary" />
          <p className="text-muted-foreground">Loading contract...</p>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <div className="text-center max-w-md">
          <WarningCircleIcon className="size-12 mx-auto mb-4 text-destructive" />
          <h2 className="text-xl font-semibold mb-2">Error Loading Contract</h2>
          <p className="text-muted-foreground mb-4">
            {error instanceof Error ? error.message : "Unknown error occurred"}
          </p>
          <Button variant="outline" onClick={() => refetch()}>
            <ArrowCounterClockwiseIcon className="size-4" />
            Retry
          </Button>
        </div>
      </div>
    );
  }

  if (!contract) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <div className="text-center">
          <FileTextIcon className="size-12 mx-auto mb-4 text-muted-foreground" />
          <p className="text-muted-foreground">Contract not found</p>
        </div>
      </div>
    );
  }

  // Clause extraction or the compliance check is still running for this
  // contract — show the same live processing screen used during the write
  // flow instead of details (clauses/risks) that don't fully exist yet.
  if (contract.active_job) {
    const isCompliance = contract.active_job.job_type === "compliance_check";
    return (
      <ContractProcessingStage
        icon={isCompliance ? ShieldCheckIcon : MagnifyingGlassPlusIcon}
        title={isCompliance ? "Checking Compliance" : "Segmenting Contract and reading clauses"}
        progress={liveProgress}
        checklist={isCompliance ? COMPLIANCE_CHECKLIST : SEGMENTATION_CHECKLIST}
        tips={isCompliance ? COMPLIANCE_TIPS : SEGMENTATION_TIPS}
      />
    );
  }

  // The pipeline stopped on its own (bad OCR, empty content, agent error) —
  // not a rejection. Offer a retry instead of showing a dead-end verdict.
  if (contract.status === ContractStatus.PROCESSING_FAILED) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <div className="text-center max-w-md">
          <WarningCircleIcon className="size-12 mx-auto mb-4 text-orange-500" />
          <h2 className="text-xl font-semibold mb-2">Processing Stopped</h2>
          <p className="text-muted-foreground mb-6">
            Something went wrong while reading or checking this contract, so
            processing stopped automatically — nobody rejected it. You can
            restart it.
          </p>
          <Button
            onClick={() => retryMutation.mutate()}
            disabled={retryMutation.isPending}
          >
            {retryMutation.isPending ? (
              <>
                <CircleNotchIcon className="size-4 animate-spin" />
                Restarting...
              </>
            ) : (
              <>
                <ArrowCounterClockwiseIcon className="size-4" />
                Restart Processing
              </>
            )}
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <TreatmentBanner
        contractId={id}
        contract={contract}
        trailing={
          <Link to="/ai-chat" search={{ contract: id }}>
            <Button variant="outline" size="sm">
              <ChatCircleTextIcon className="size-4 mr-1.5" />
              Ask AI about this contract
            </Button>
          </Link>
        }
      />

      {/* Tabs */}
      <Tabs
        tabs={[
          { id: "overview", label: "Overview" },
          { id: "clauses", label: "Clauses" },
          { id: "law", label: "Law" },
          { id: "comments", label: "Comments" },
          { id: "activity", label: "Activity" },
          { id: "versions", label: "Versions" },
          { id: "rounds", label: "Rounds" },
      { id: "rounds", label: "Rounds" },
          { id: "edit", label: "Edit" },
        ]}
        activeTab={activeTab}
        onTabChange={setActiveTab}
      >
        <TabContent value="overview" activeTab={activeTab}>
          <div className="space-y-4">
            <PresenceBanner contractId={id} />
            <OverviewContent
              contract={contract}
              setActiveTab={setActiveTab}
              onNavigateToClause={handleNavigateToClause}
              decision={<ApprovalPanel contractId={id} />}
              onOpenLawArticle={openLawArticle}
              onRewriteClause={(clauseId) => {
                const clause = contract.clauses?.find((c) => String(c.clause_id) === clauseId);
                if (clause) handleRegenerateClause(clause);
              }}
            />
            {/* FR-COMP-09 */}
            <ContractJurisdictions
              contractId={id}
              record={contract.jurisdictions}
              canEdit={myOrg?.role === "admin" || myOrg?.role === "editor"}
              onNavigateToClause={handleNavigateToClause}
            />
            {/* FR-REV-06: once there are clauses to point at. */}
            {!!contract.clauses?.length && (
              <OwnerRequirements
                contractId={id}
                clauses={contract.clauses}
                canEdit={myOrg?.role === "admin" || myOrg?.role === "editor"}
              />
            )}
          </div>
        </TabContent>

        {/* Law Tab (FR-LAW-08) */}
        <TabContent value="law" activeTab={activeTab}>
          <ContractLaw
            contract={contract}
            selectedArticleId={lawArticle}
            onSelectArticle={openLawArticle}
            onNavigateToClause={handleNavigateToClause}
          />
        </TabContent>

        {/* Clauses Tab */}
        <TabContent value="clauses" activeTab={activeTab}>
          <div className="p-6 border rounded-xl shadow-island bg-card">
            <div className="flex items-center justify-between gap-3 mb-4 flex-wrap">
              <h3 className="text-lg font-semibold">
                <ListBulletsIcon className="size-5 text-primary inline me-2 mb-1" />{" "}
                Extracted Clauses
              </h3>
              {!!contract.clauses?.length && (
                <div className="relative w-full sm:w-64">
                  <MagnifyingGlassIcon className="size-4 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
                  <Input
                    placeholder="Search clauses..."
                    value={clauseSearch}
                    onChange={(e) => setClauseSearch(e.target.value)}
                    className="pl-9"
                  />
                </div>
              )}
            </div>
            {(() => {
              const query = clauseSearch.trim().toLowerCase();
              const filteredClauses = query
                ? (contract.clauses || []).filter(
                    (c) =>
                      c.heading?.toLowerCase().includes(query) ||
                      c.text?.toLowerCase().includes(query) ||
                      c.clause_id?.toLowerCase().includes(query)
                  )
                : contract.clauses || [];

              if (query && filteredClauses.length === 0) {
                return (
                  <p className="text-center py-12 text-sm text-muted-foreground">
                    No clauses match "{clauseSearch}".
                  </p>
                );
              }

              return (
                <ClauseList
                  clauses={filteredClauses}
                  fromTemplate={contract.source === "drafted" && !!contract.template}
                  findings={contract.risks || []}
                  // DRAFT = extraction never ran (fresh upload, job not
                  // started yet) — show "not processed yet". Anything past
                  // DRAFT ran extraction, so an empty list genuinely means
                  // the AI read the document and found no clauses ("this
                  // contract doesn't have any clauses"), not a crash.
                  // PROCESSING_FAILED and live jobs never reach this tab
                  // (they early-return above).
                  hasBeenProcessed={contract.status !== ContractStatus.DRAFT}
                  onRegenerateClick={handleRegenerateClause}
                  highlightedClauseId={highlightClauseId}
                />
              );
            })()}
          </div>
        </TabContent>

        {/* Comments Tab */}
        <TabContent value="comments" activeTab={activeTab}>
          <CommentsPanel contractId={id} />
        </TabContent>

        {/* Activity Tab */}
        <TabContent value="activity" activeTab={activeTab}>
          <ContractActivity contractId={id} onViewVersion={handleViewVersion} />
        </TabContent>

        {/* Versions Tab */}
        <TabContent value="versions" activeTab={activeTab}>
          <ContractVersions contractId={id} highlightedVersion={highlightVersion} />
        </TabContent>

        {/* Rounds Tab (FR-REV-07) */}
        <TabContent value="rounds" activeTab={activeTab}>
          <ContractRounds
            contractId={id}
            clauses={contract.clauses ?? []}
            canEdit={myOrg?.role === "admin" || myOrg?.role === "editor"}
          />
        </TabContent>

        {/* Edit Tab */}
        <TabContent value="edit" activeTab={activeTab}>
          <motion.div
            className="grid gap-4 min-h-[calc(95vh-8rem)] overflow-hidden"
            style={{
              gridTemplateColumns:
                content.length > 0 && showSuggestions ? "5fr 3fr" : "1fr",
            }}
            transition={{ duration: 0.3, ease: "easeInOut" }}
            layout
          >
            <motion.div className="space-y-4" layout>
              {versionConflict && (
                <ConflictResolutionPanel
                  conflict={versionConflict}
                  myContent={content}
                  onKeepMine={handleKeepMine}
                  onKeepTheirs={handleKeepTheirs}
                  isSaving={updateContractMutation.isPending}
                />
              )}

              <MetadataForm
                metadata={metadata}
                onMetadataChange={setMetadata}
                showSuggestions={showSuggestions && content.length > 0}
                onShowSuggestionsChange={setShowSuggestions}
                onTemplatesClick={() => setIsTemplateDialogOpen(true)}
              />

              <CollabTextEditor
                ref={editorRef}
                contractId={id}
                initialContent={contract.content || ""}
                collaborator={collaborator}
                onContentChange={setContent}
              />

              <div className="flex items-center justify-end gap-2">
                <Button
                  variant="outline"
                  onClick={() => setActiveTab("overview")}
                  disabled={updateContractMutation.isPending}
                >
                  Cancel
                </Button>
                <Button
                  variant="default"
                  onClick={handleSaveChanges}
                  disabled={
                    updateContractMutation.isPending || !content.trim() || !!versionConflict
                  }
                >
                  {updateContractMutation.isPending ? (
                    <>
                      <CircleNotchIcon className="size-4 mr-2 animate-spin" />
                      Saving...
                    </>
                  ) : (
                    "Save Changes"
                  )}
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
                  className="max-h-[calc(95vh-8rem)]"
                >
                  <ClauseSuggestions
                    suggestions={suggestionsMutation.data?.suggestions || []}
                    onInsertClause={handleInsertClause}
                    onAskAI={handleAskAI}
                    isLoading={suggestionsMutation.isPending}
                    paragraph={suggestionsMutation.data?.paragraph}
                    disabledReason={aiDisabledReason}
                    insertedIds={insertedSuggestionIds}
                  />
                </motion.div>
              )}
            </AnimatePresence>
          </motion.div>
        </TabContent>
      </Tabs>

      {/* Template Dialog */}
      <TemplateDialog
        isOpen={isTemplateDialogOpen}
        onOpenChange={setIsTemplateDialogOpen}
        onSelectTemplate={(templateId) => {
          editorRef.current?.setContent(getTemplateContent(templateId));
          editorRef.current?.focus();
          setIsTemplateDialogOpen(false);
        }}
      />

      {/* Copilot Assistant */}
      {selectedClause && (
        <CopilotAssistant
          isOpen={isCopilotOpen}
          onClose={() => {
            setIsCopilotOpen(false);
            setSelectedClause(null);
          }}
          contractId={id}
          contractVersion={contract.version}
          clause={selectedClause}
          findings={findingsForClause(contract.risks, selectedClause.clause_id)}
          hasBeenAnalyzed={!!contract.risks}
          fromTemplate={contract.source === "drafted" && !!contract.template}
        />
      )}
    </div>
  );
}

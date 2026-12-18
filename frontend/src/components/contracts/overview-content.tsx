import { MandatoryChecklistCard } from "@/components/contracts/mandatory-checklist";
import {
  ArrowSquareOutIcon,
  CalendarBlankIcon,
  CaretDownIcon,
  CaretRightIcon,
  SealCheckIcon,
  CheckCircleIcon,
  CircleIcon,
  ClockIcon,
  FileImageIcon,
  FileMagnifyingGlassIcon,
  InfoIcon,
  ListBulletsIcon,
  PencilSimpleLineIcon,
  RulerIcon,
  ScalesIcon,
  ShieldCheckIcon,
  ShieldIcon,
  ShieldWarningIcon,
  TagIcon,
  WarningCircleIcon,
  WarningIcon,
} from "@phosphor-icons/react";
import {
  contractActions,
  type ContractDocument,
  type ComplianceFinding,
  type Clause,
  type LegalVerdict,
} from "@/actions/contracts";
import { getStatusColor, getStatusLabel } from "@/lib/contract-status";
import { humanize } from "@/lib/format";
import { useContractLaw } from "@/actions/hooks/use-contracts";
import { useDecisions } from "@/actions/hooks/use-review-rounds";
import { organizationsActions } from "@/actions/organizations";
import { DecisionPill, FindingDecisionControl } from "@/components/review/finding-decision";
import { useQuery } from "@tanstack/react-query";
import { useAiActionsDisabled } from "@/actions/hooks/use-health";
import { Button } from "@/components/ui/button";
import { CitationLine, LawCitation } from "@/components/contracts/law-citation";
import { formatDate } from "date-fns";
import { useState, useEffect, type ReactNode } from "react";
import { motion } from "motion/react";

const IMAGE_EXTENSIONS = ["jpg", "jpeg", "png", "webp", "heic", "bmp", "tiff"];
const CLAUSE_PREVIEW_COUNT = 4;
const SEVERITIES = ["critical", "high", "medium", "low"] as const;

// FR-LAW-14/15: the title says the verdict; the badge says where it comes
// from (like "Legal limit") and its tooltip what the verdict means.
const VERDICT_MEANING: Record<LegalVerdict, string> = {
  void: "The cited article makes this clause null: it would have no effect.",
  reducible_by_judge: "The cited article lets a judge reduce or set aside this clause.",
  missing_mandatory: "The cited article requires the contract to contain this.",
};

function getFileExtension(fileName?: string): string | null {
  if (!fileName || !fileName.includes(".")) return null;
  return fileName.split(".").pop()?.toLowerCase() || null;
}

interface OverviewContentProps {
  contract: ContractDocument;
  setActiveTab?: (tabId: string) => void;
  // Jumps to the Clauses tab and scrolls/highlights the clause a finding
  // is attached to (FR-UI-03: risks deep-link to their clause).
  onNavigateToClause?: (clauseId: string) => void;
  // Opens the Law tab on a cited article (FR-LAW-08).
  onOpenLawArticle?: (articleId: string) => void;
  // Opens the clause rewrite (regenerate → diff → confirm, FR-AI-07).
  onRewriteClause?: (clauseId: string) => void;
  /** Rendered right after the findings: the reviewer's sign-off. */
  decision?: ReactNode;
}

/**
 * The answer to "can I sign this?", first. Worded only from what the
 * backend computed (recommendation + executive_summary, derived from the
 * findings), and never shown when the check didn't run or failed (NFR-01).
 */
function Verdict({ contract }: { contract: ContractDocument }) {
  const stage = contract.compliance?.status;
  const checked = stage === "done" || stage === "stale";
  const ready = contract.recommendation === "APPROVE";

  let tone: "ok" | "warn" | "muted" | "bad" = "muted";
  let title = "Not checked yet";
  let body: ReactNode = "Run the compliance check to get findings and a recommendation for this contract.";
  if (stage === "running") {
    title = "Check in progress";
    body = "Findings and a recommendation appear here when it finishes.";
  } else if (stage === "failed") {
    tone = "bad";
    title = "The last check failed";
    body = "There is no recommendation, because not every check ran. Run it again before relying on this contract.";
  } else if (checked && (!contract.recommendation || contract.compliance_score_version == null)) {
    // Checks from before #44 let the model decide; don't present that as a verdict.
    title = "No current recommendation";
    body = "This check ran before recommendations were computed from the findings. Run it again to get one.";
  } else if (checked) {
    tone = ready ? "ok" : "warn";
    title = ready ? "No blocking issues found" : "Review needed before approval";
    body = contract.executive_summary || (ready ? "Every check ran and nothing serious was found." : "");
  }

  const Icon = tone === "ok" ? SealCheckIcon : tone === "muted" ? InfoIcon : WarningCircleIcon;
  const iconClass =
    tone === "ok"
      ? "bg-emerald-500/10 text-emerald-700"
      : tone === "warn"
      ? "bg-amber-500/10 text-amber-700"
      : tone === "bad"
      ? "bg-red-500/10 text-red-700"
      : "bg-muted text-muted-foreground";

  return (
    <div className="flex items-start gap-4">
      <span className={`grid size-11 shrink-0 place-items-center rounded-full ${iconClass}`}>
        <Icon className="size-5" weight="bold" />
      </span>
      <div className="min-w-0">
        <h2 className="text-lg font-title font-semibold leading-snug">{title}</h2>
        {body ? <p className="mt-1 text-sm text-muted-foreground text-pretty max-w-3xl">{body}</p> : null}
        {stage === "stale" && (
          <p className="mt-2 text-xs text-amber-700">
            The contract changed after this check. Run it again to update the findings.
          </p>
        )}
        {checked && !!contract.policy_check?.coverage_gaps?.length && (
          <p className="mt-2 text-xs text-amber-700">
            Not checked against: {contract.policy_check.coverage_gaps.join(", ")}. No selected policy covers{" "}
            {contract.policy_check.coverage_gaps.length > 1 ? "these jurisdictions" : "this jurisdiction"}.
          </p>
        )}
      </div>
    </div>
  );
}

export function OverviewContent({
  contract,
  setActiveTab,
  onNavigateToClause,
  decision,
  onOpenLawArticle,
  onRewriteClause,
}: OverviewContentProps) {
  const { disabled: aiDisabled, reason: aiDisabledReason } = useAiActionsDisabled();
  // Article details for law citations (law, JO ref, dates, links), fetched
  // only when some finding cites law.
  const citesLaw = (contract.risks ?? []).some((r) => r.law_references?.length);
  const law = useContractLaw(contract._id, citesLaw);
  const lawArticles = new Map((law.data?.articles ?? []).map((a) => [a.article_id, a]));
  // FR-REV-05: the owner's decisions, keyed by finding fingerprint. They
  // sit next to each finding and never change it.
  const hasFingerprints = (contract.risks ?? []).some((r) => r.fingerprint);
  const decisions = useDecisions(contract._id, hasFingerprints);
  const decisionByFp = new Map((decisions.data?.decisions ?? []).map((d) => [d.fingerprint, d]));
  const { data: org } = useQuery({ queryKey: ["org", "me"], queryFn: organizationsActions.getMyOrg });
  const canEdit = org?.role === "admin" || org?.role === "editor";
  const [expandedRisks, setExpandedRisks] = useState<Set<string>>(new Set());
  const [showAllRisks, setShowAllRisks] = useState(false);
  const [severityFilter, setSeverityFilter] = useState<string | null>(null);

  const getSeverityColor = (severity: string) => {
    switch (severity?.toLowerCase()) {
      case "critical":
        return "bg-red-500/10 text-red-700 border-red-500/20";
      case "high":
        return "bg-orange-500/10 text-orange-700 border-orange-500/20";
      case "medium":
        return "bg-yellow-500/10 text-yellow-700 border-yellow-500/20";
      case "low":
        return "bg-blue-500/10 text-blue-700 border-blue-500/20";
      default:
        return "bg-muted text-muted-foreground border-border";
    }
  };

  const getSeverityIcon = (severity: string) => {
    switch (severity?.toLowerCase()) {
      case "critical":
        return <WarningCircleIcon className="size-4" />;
      case "high":
        return <WarningIcon className="size-4" />;
      case "medium":
        return <WarningCircleIcon className="size-4" />;
      case "low":
        return <CircleIcon className="size-4" />;
      default:
        return <InfoIcon className="size-4" />;
    }
  };

  const toggleRisk = (findingId: string) => {
    const newExpanded = new Set(expandedRisks);
    if (newExpanded.has(findingId)) {
      newExpanded.delete(findingId);
    } else {
      newExpanded.add(findingId);
    }
    setExpandedRisks(newExpanded);
  };

  const hasRisks = !!contract.risks && contract.risks.length > 0;
  const hasClauses = !!contract.clauses && contract.clauses.length > 0;

  // Group risks by severity — drives both the breakdown cards (which
  // double as filter toggles) and the severity filter itself.
  const groupedRisks = (contract.risks || []).reduce((acc, risk) => {
    const severity = risk.severity.toLowerCase();
    if (!acc[severity]) acc[severity] = [];
    acc[severity].push(risk);
    return acc;
  }, {} as Record<string, ComplianceFinding[]>);

  const riskStats = {
    critical: groupedRisks.critical?.length || 0,
    high: groupedRisks.high?.length || 0,
    medium: groupedRisks.medium?.length || 0,
    low: groupedRisks.low?.length || 0,
  };

  // Most severe first: the collapsed list shows three, and the agents' order
  // (with rule-engine findings appended) would otherwise hide a high finding.
  const severityRank = (r: ComplianceFinding) => {
    const i = (SEVERITIES as readonly string[]).indexOf(r.severity.toLowerCase());
    return i === -1 ? SEVERITIES.length : i;
  };
  const visibleRisks = (
    severityFilter
      ? contract.risks?.filter((r) => r.severity.toLowerCase() === severityFilter) || []
      : contract.risks || []
  )
    .slice()
    .sort((a, b) => severityRank(a) - severityRank(b));

  const toggleSeverityFilter = (severity: string) => {
    setSeverityFilter((current) => (current === severity ? null : severity));
    setShowAllRisks(false);
  };

  // Preview shows the first N — "+N more" must count off that same N, not
  // a different number (this used to show slice(0, 4) but the "+more" math
  // subtracted 6, so a 5- or 6-clause contract got no link at all and every
  // other count was wrong).
  const clausesTotal = contract.clauses?.length || 0;
  const clausesRemaining = Math.max(clausesTotal - CLAUSE_PREVIEW_COUNT, 0);

  return (
    <div className="space-y-6">
      {/* Verdict first: status and dates on one line, then the
          recommendation the check produced (the title is already the page
          header, so it isn't repeated here). */}
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.2 }}
        className="p-6 border rounded-xl shadow-island bg-card"
      >
        <div className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-muted-foreground">
          <span
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold ${getStatusColor(
              contract.status
            )}`}
          >
            <span className="size-1.5 rounded-full bg-current" />
            {getStatusLabel(contract.status)}
          </span>
          <span>Version {contract.version || 1}</span>
          <span className="flex items-center gap-1.5">
            <TagIcon className="size-3.5" />
            {humanize(contract.category) || "Uncategorized"}
          </span>
          <span className="flex items-center gap-1.5">
            <CalendarBlankIcon className="size-3.5" />
            Uploaded {formatDate(new Date(contract.created_at || ""), "MMM d, yyyy")}
          </span>
          <span className="flex items-center gap-1.5">
            <ClockIcon className="size-3.5" />
            Updated {formatDate(new Date(contract.last_updated || ""), "MMM d, yyyy")}
          </span>
        </div>
        <Verdict contract={contract} />
      </motion.div>

      {/* Metric row — always the same four cards in the same order, so the
          layout never shifts between a treated and an untreated contract
          (FR-UI-02). Each card carries its own guided empty state instead
          of the whole card disappearing. */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.2, delay: 0.05 }}
          className="p-5 border rounded-xl shadow-island bg-card"
        >
          <div className="flex items-center justify-between mb-2">
            <ShieldIcon className="size-5 text-muted-foreground" />
            <span className="text-xs font-medium text-muted-foreground">Compliance</span>
          </div>
          {contract.compliance_score != null ? (
            <>
              <div className="text-2xl font-title font-semibold">
                {(contract.compliance_score * 100).toFixed(0)}%
              </div>
              <p className="text-xs text-muted-foreground mt-1">
                {contract.compliance_score_version == null
                  ? "Older AI-reported score: run the check again"
                  : contract.compliance_score >= 0.9
                  ? "Excellent compliance"
                  : contract.compliance_score >= 0.7
                  ? "Good compliance"
                  : "Needs attention"}
              </p>
            </>
          ) : (
            <p className="text-xs text-muted-foreground mt-1">Not checked yet</p>
          )}
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.2, delay: 0.08 }}
          className="p-5 border rounded-xl shadow-island bg-card"
        >
          <div className="flex items-center justify-between mb-2">
            <ListBulletsIcon className="size-5 text-muted-foreground" />
            <span className="text-xs font-medium text-muted-foreground">Clauses</span>
          </div>
          <div className="text-2xl font-title font-semibold">{clausesTotal}</div>
          <p className="text-xs text-muted-foreground mt-1">
            {!hasClauses
              ? "Not extracted yet"
              : contract.extraction_coverage == null
              ? "Extracted from this document"
              : `${Math.round(contract.extraction_coverage * 100)}% of the document, ${
                  contract.extraction_method === "anchors"
                    ? "split by the AI and matched to the text"
                    : "split on its numbering"
                }`}
          </p>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.2, delay: 0.11 }}
          className="p-5 border rounded-xl shadow-island bg-card"
        >
          <div className="flex items-center justify-between mb-2">
            <ShieldWarningIcon className="size-5 text-muted-foreground" />
            <span className="text-xs font-medium text-muted-foreground">Risk findings</span>
          </div>
          <div className="text-2xl font-title font-semibold">{contract.risks?.length || 0}</div>
          <div className="flex items-center gap-1.5 flex-wrap mt-1">
            {hasRisks ? (
              <>
                {riskStats.critical > 0 && (
                  <span className="text-xs px-1.5 py-0.5 rounded bg-red-500/10 text-red-700">
                    {riskStats.critical} critical
                  </span>
                )}
                {riskStats.high > 0 && (
                  <span className="text-xs px-1.5 py-0.5 rounded bg-orange-500/10 text-orange-700">
                    {riskStats.high} high
                  </span>
                )}
                {riskStats.critical === 0 && riskStats.high === 0 && (
                  <span className="text-xs text-muted-foreground">No critical/high findings</span>
                )}
              </>
            ) : (
              <p className="text-xs text-muted-foreground">Not checked yet</p>
            )}
          </div>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.2, delay: 0.14 }}
          className="p-5 border rounded-xl shadow-island bg-card"
        >
          <div className="flex items-center justify-between mb-2">
            <CalendarBlankIcon className="size-5 text-muted-foreground" />
            <span className="text-xs font-medium text-muted-foreground">Last updated</span>
          </div>
          <div className="text-2xl font-title font-semibold">
            {formatDate(new Date(contract.last_updated || ""), "MMM d")}
          </div>
          <p className="text-xs text-muted-foreground mt-1">Version {contract.version || 1}</p>
        </motion.div>
      </div>

      {contract.law_check?.template_checklist && (
        <MandatoryChecklistCard checklist={contract.law_check.template_checklist} />
      )}

      {/* Risk Analysis Section */}
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.2, delay: 0.15 }}
        className="p-5 border rounded-xl shadow-island bg-card"
      >
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-semibold flex items-center gap-2 text-foreground/80">
            <ShieldWarningIcon className="size-4 text-muted-foreground" />
            Findings
          </h3>
          {hasRisks && (
            <span className="text-xs font-medium px-2 py-1 rounded-full bg-muted text-foreground/70">
              {contract.risks!.length} findings
            </span>
          )}
        </div>

        {!hasRisks ? (
          <div className="flex items-center gap-3 py-6 text-muted-foreground">
            {contract.compliance?.status === "done" || contract.compliance?.status === "stale" ? (
              <div className="size-9 rounded-full bg-emerald-500/10 flex items-center justify-center shrink-0">
                <ShieldCheckIcon className="size-4 text-emerald-600" />
              </div>
            ) : (
              <div className="size-9 rounded-full bg-muted flex items-center justify-center shrink-0">
                <InfoIcon className="size-4 text-muted-foreground" />
              </div>
            )}
            <p className="text-sm">
              {contract.compliance?.status === "done" || contract.compliance?.status === "stale"
                ? "The compliance check found nothing to report in this contract."
                : "No findings yet. They appear here once the compliance check has run."}
            </p>
          </div>
        ) : (
          <>
            {/* Risk Breakdown Cards — also act as a severity filter; click
                one to narrow the list below, click again to clear it. */}
            <div className="flex flex-wrap gap-2 mb-4" role="group" aria-label="Filter by severity">
              {SEVERITIES.filter((s) => groupedRisks[s]?.length).map((severity) => (
                <button
                  key={severity}
                  onClick={() => toggleSeverityFilter(severity)}
                  aria-pressed={severityFilter === severity}
                  className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-full border text-xs transition-colors focus-visible:outline-2 focus-visible:outline-primary ${
                    severityFilter === severity
                      ? "border-primary/60 bg-primary/10"
                      : "border-border bg-card hover:border-primary/40"
                  }`}
                >
                  {getSeverityIcon(severity)}
                  <span className="font-medium capitalize">{severity}</span>
                  <span className="font-semibold tabular-nums">{groupedRisks[severity].length}</span>
                </button>
              ))}
            </div>
            {severityFilter && (
              <button
                onClick={() => setSeverityFilter(null)}
                className="text-xs text-primary hover:underline mb-3"
              >
                Show all severities
              </button>
            )}

            {/* Top Risk Findings */}
            <div className="space-y-2">
              {(showAllRisks ? visibleRisks : visibleRisks.slice(0, 3)).map((risk) => {
                const isExpanded = expandedRisks.has(risk.finding_id);
                return (
                  <div
                    key={risk.finding_id}
                    className={`border rounded-lg overflow-hidden transition-all ${
                      isExpanded ? "border-primary/30" : "border-border/50"
                    }`}
                  >
                    <button
                      onClick={() => toggleRisk(risk.finding_id)}
                      className="w-full"
                    >
                      <div className="p-3 hover:bg-muted/30 transition-colors">
                        <div className="flex items-start justify-between gap-3">
                          <div className="flex-1 min-w-0">
                            <div className="flex items-center gap-2 mb-1">
                              <span
                                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium border ${getSeverityColor(
                                  risk.severity
                                )}`}
                              >
                                {getSeverityIcon(risk.severity)}
                                {humanize(risk.severity)}
                              </span>
                              <span className="text-xs text-muted-foreground">
                                {humanize(risk.domain)}
                              </span>
                              {risk.source === "rule_engine" && (
                                <span
                                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-muted text-foreground"
                                  title="Found by a deterministic check of a limit stated in law, not by the AI"
                                >
                                  <RulerIcon className="size-3.5" />
                                  Legal limit
                                </span>
                              )}
                              {risk.uncited && (
                                <span
                                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-amber-500/10 text-amber-700"
                                  title="The law it cited could not be verified, so the citation was removed"
                                >
                                  <WarningIcon className="size-3.5" />
                                  Legal basis not verified
                                </span>
                              )}
                              {risk.sourced === false && (
                                <span
                                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-gray-500/10 text-gray-700"
                                  title="It cites none of the policies selected for this check, nor any law: read it as the AI's observation, not a policy breach"
                                >
                                  <WarningIcon className="size-3.5" />
                                  AI observation, not grounded in your selected policies
                                </span>
                              )}
                              {risk.fingerprint && decisionByFp.get(risk.fingerprint) && (
                                <DecisionPill decision={decisionByFp.get(risk.fingerprint)!} />
                              )}
                              {risk.legal_verdict && VERDICT_MEANING[risk.legal_verdict] && (
                                <span
                                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-muted text-foreground"
                                  title={`${
                                    risk.source === "law_checklist"
                                      ? "Found by the checklist of elements the law requires"
                                      : "Found by the AI's review of this clause against the cited article"
                                  }. ${VERDICT_MEANING[risk.legal_verdict]}`}
                                >
                                  <ScalesIcon className="size-3.5" />
                                  {risk.source === "law_checklist" ? "Legal checklist" : "Legal review"}
                                </span>
                              )}
                            </div>
                            <h4 className="text-sm font-semibold mb-1 w-full text-start">
                              {risk.title}
                            </h4>
                            <p className="text-xs text-muted-foreground line-clamp-1 w-full text-start">
                              {risk.description}
                            </p>
                            {/* The legal basis on the row itself: article, law and its words. */}
                            {(risk.law_references ?? []).slice(0, 2).map((ref) => (
                              <span key={ref.article_id} className="mt-1.5 flex w-full">
                                <CitationLine reference={ref} article={lawArticles.get(ref.article_id)} />
                              </span>
                            ))}
                          </div>
                          <div className="flex items-center gap-2 shrink-0">
                            <span
                              className="text-xs text-muted-foreground tabular-nums"
                              title="How sure the check is about this finding"
                            >
                              Confidence {(risk.confidence_score * 100).toFixed(0)}%
                            </span>
                            {isExpanded ? (
                              <CaretDownIcon className="size-4 text-muted-foreground" />
                            ) : (
                              <CaretRightIcon className="size-4 text-muted-foreground" />
                            )}
                          </div>
                        </div>
                      </div>
                    </button>

                    {isExpanded && (
                      <div className="px-3 pb-3 space-y-3 border-t border-border/50 animate-in slide-in-from-top-2">
                        <div className="pt-3">
                          <FindingDecisionControl
                            contractId={contract._id}
                            fingerprint={risk.fingerprint}
                            decision={risk.fingerprint ? decisionByFp.get(risk.fingerprint) : undefined}
                            canEdit={canEdit}
                          />
                        </div>
                        {/* FR-LAW-14: every law finding in Arabic too */}
                        {(risk.title_ar || risk.description_ar) && (
                          <div className="pt-3">
                            <h5 className="text-xs font-semibold text-muted-foreground mb-1.5 uppercase">Arabic</h5>
                            <div dir="rtl" lang="ar" className="p-2 bg-muted/40 rounded-lg flex flex-col gap-1">
                              {risk.title_ar && <p className="text-sm font-semibold text-pretty">{risk.title_ar}</p>}
                              {risk.description_ar && <p className="text-sm text-pretty">{risk.description_ar}</p>}
                            </div>
                          </div>
                        )}
                        {/* Affected Clauses — deep-link to the Clauses tab */}
                        {risk.affected_clauses &&
                          risk.affected_clauses.length > 0 && (
                            <div>
                              <h5 className="text-xs font-semibold text-muted-foreground mb-1.5">
                                Affected clauses
                              </h5>
                              <div className="space-y-1.5">
                                {risk.affected_clauses.map((clause, idx) =>
                                  onNavigateToClause ? (
                                    <button
                                      key={idx}
                                      onClick={() => onNavigateToClause(clause.clause_id)}
                                      className="group w-full text-left p-2 bg-muted/30 hover:bg-muted/60 rounded text-xs transition-colors"
                                    >
                                      <span className="font-medium text-foreground underline-offset-2 group-hover:underline">
                                        {clause.heading || `Clause ${clause.clause_id}`}
                                      </span>
                                      {clause.excerpt && ` - ${clause.excerpt}`}
                                    </button>
                                  ) : (
                                    <div
                                      key={idx}
                                      className="p-2 bg-muted/30 rounded text-xs"
                                    >
                                      <span className="font-medium">
                                        {clause.heading || `Clause ${clause.clause_id}`}
                                      </span>
                                      {clause.excerpt && ` - ${clause.excerpt}`}
                                    </div>
                                  )
                                )}
                              </div>
                            </div>
                          )}

                        {/* Policy Violations */}
                        {risk.policy_violations &&
                          risk.policy_violations.length > 0 && (
                            <div>
                              <h5 className="text-xs font-semibold text-muted-foreground mb-1.5">
                                Policy breaches
                              </h5>
                              <div className="space-y-1.5">
                                {risk.policy_violations.map(
                                  (violation, idx) => (
                                    <div
                                      key={idx}
                                      className="p-2 bg-yellow-500/10 rounded text-xs border border-yellow-500/20"
                                    >
                                      <div className="font-medium text-yellow-700">
                                        {violation.policy_name}
                                        {violation.policy_clause_title && (
                                          <span className="font-normal"> · {violation.policy_clause_title}</span>
                                        )}
                                      </div>
                                      <div className="text-muted-foreground mt-0.5">
                                        {violation.requirement}
                                      </div>
                                    </div>
                                  )
                                )}
                              </div>
                            </div>
                          )}

                        {/* Legal basis (FR-LAW-08): only citations the backend verified */}
                        {risk.law_references && risk.law_references.length > 0 && (
                          <div>
                            <h5 className="text-xs font-semibold text-muted-foreground mb-1.5">
                              Legal basis
                            </h5>
                            <div className="flex flex-col gap-1.5">
                              {risk.law_references.map((ref, idx) => (
                                <LawCitation
                                  key={`${ref.article_id}-${idx}`}
                                  reference={ref}
                                  article={lawArticles.get(ref.article_id)}
                                  onOpen={onOpenLawArticle}
                                />
                              ))}
                              {law.isError && (
                                <p className="text-xs text-muted-foreground">
                                  Couldn't load the article details.{" "}
                                  <button
                                    type="button"
                                    onClick={() => law.refetch()}
                                    className="font-medium text-orange-700 hover:underline"
                                  >
                                    Retry
                                  </button>
                                </p>
                              )}
                            </div>
                          </div>
                        )}
                        {risk.uncited && (
                          <p className="text-xs text-amber-700 bg-amber-500/10 rounded-lg p-2">
                            This finding cited law, but the cited article or quote did not match the
                            official text given to the check, so the citation was removed. Treat its legal basis as unverified.
                          </p>
                        )}

                        {/* FR-LAW-14: a compliant wording, applied only through the clause rewrite */}
                        {risk.proposed_text && (() => {
                          const clauseId = risk.affected_clauses?.[0]?.clause_id;
                          const reason = aiDisabled
                            ? aiDisabledReason
                            : !clauseId || !onRewriteClause
                              ? "This finding isn't attached to a clause"
                              : undefined;
                          return (
                            <div>
                              <h5 className="text-xs font-semibold text-muted-foreground mb-1.5 uppercase">
                                Proposed wording
                              </h5>
                              <p
                                dir="auto"
                                className="p-2 bg-muted/40 rounded-lg text-xs whitespace-pre-wrap text-pretty"
                              >
                                {risk.proposed_text}
                              </p>
                              {risk.proposed_text_ar && (
                                <>
                                  <p className="mt-2 mb-1 text-xs text-muted-foreground">
                                    In Arabic, to read: the rewrite keeps the clause's language.
                                  </p>
                                  <p
                                    dir="rtl"
                                    lang="ar"
                                    className="p-2 bg-muted/40 rounded-lg text-sm whitespace-pre-wrap text-pretty"
                                  >
                                    {risk.proposed_text_ar}
                                  </p>
                                </>
                              )}
                              <div className="mt-2 flex items-center gap-3 flex-wrap">
                                <span title={reason}>
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    disabled={!!reason}
                                    onClick={() => clauseId && onRewriteClause?.(clauseId)}
                                  >
                                    <PencilSimpleLineIcon className="size-4" />
                                    Rewrite the clause
                                  </Button>
                                </span>
                                <span className="text-xs text-muted-foreground">
                                  You review the change before it is saved.
                                </span>
                              </div>
                            </div>
                          );
                        })()}

                        {/* Remediation Actions */}
                        {risk.remediation_actions &&
                          risk.remediation_actions.length > 0 && (
                            <div>
                              <h5 className="text-xs font-semibold text-muted-foreground mb-1.5">
                                Recommended actions
                              </h5>
                              <div className="space-y-1.5">
                                {risk.remediation_actions
                                  .sort((a, b) => a.priority - b.priority)
                                  .map((action, idx) => (
                                    <div
                                      key={idx}
                                      className="flex items-start gap-2 p-2 bg-blue-500/10 rounded text-xs border border-blue-500/20"
                                    >
                                      <CheckCircleIcon className="size-3 text-blue-700 mt-0.5 shrink-0" />
                                      <div className="flex-1">
                                        <div className="font-medium text-blue-700">
                                          {action.action_type.replace(
                                            /_/g,
                                            " "
                                          )}
                                        </div>
                                        <div className="text-muted-foreground mt-0.5">
                                          {action.description}
                                        </div>
                                      </div>
                                    </div>
                                  ))}
                              </div>
                            </div>
                          )}

                        {/* Business Consequence */}
                        {risk.business_consequence && (
                          <div>
                            <h5 className="text-xs font-semibold text-muted-foreground mb-1.5">
                              Business impact
                            </h5>
                            <div className="p-2 bg-red-500/10 rounded text-xs border border-red-500/20 text-red-700">
                              {risk.business_consequence}
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
              {visibleRisks.length === 0 && (
                <p className="text-sm text-muted-foreground py-4 text-center">
                  No {severityFilter} findings.
                </p>
              )}
            </div>
            {visibleRisks.length > 3 && (
              <div className="text-center pt-2">
                <button
                  onClick={() => setShowAllRisks(!showAllRisks)}
                  className="text-xs text-primary hover:text-primary/80 hover:underline transition-colors font-medium font-title"
                >
                  {showAllRisks
                    ? "Show less"
                    : `+${visibleRisks.length - 3} more risk findings`}
                </button>
              </div>
            )}
          </>
        )}
      </motion.div>

      {decision}

      {contract._id && (
        <OriginalDocumentCard
          contractId={contract._id}
          fileName={contract.file_name}
        />
      )}

      {/* Clauses Preview */}
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.2, delay: 0.2 }}
        className="p-5 border rounded-xl shadow-island bg-card"
      >
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-semibold flex items-center gap-2 text-foreground/80">
            <ListBulletsIcon className="size-4 text-muted-foreground" />
            Clauses
          </h3>
          {hasClauses && (
            <span className="text-xs font-medium px-2 py-1 rounded-full bg-muted text-foreground/70">
              {clausesTotal} total
            </span>
          )}
        </div>

        {!hasClauses ? (
          <div className="flex items-center gap-3 py-6 text-muted-foreground">
            <div className="size-9 rounded-full bg-muted flex items-center justify-center shrink-0">
              <FileMagnifyingGlassIcon className="size-4 text-muted-foreground" />
            </div>
            <p className="text-sm">
              {contract.status === "draft"
                ? "Clauses haven't been extracted yet."
                : "No clauses were identified in this contract."}
            </p>
          </div>
        ) : (
          <>
            <div className="grid grid-cols-1 gap-3">
              {contract.clauses!.slice(0, CLAUSE_PREVIEW_COUNT).map((clause: Clause) => (
                <div key={clause.clause_id}>
                  <div className="flex items-start gap-2">
                    <div className="flex-1 min-w-0">
                      {clause.heading && (
                        <h4 className="text-xs font-bold mb-1 text-foreground/80">
                          {clause.heading}
                        </h4>
                      )}
                      <p className="text-xs text-muted-foreground line-clamp-3">
                        {clause.text}
                      </p>
                    </div>
                  </div>
                </div>
              ))}
            </div>
            {clausesRemaining > 0 && (
              <div className="mt-3 text-center">
                {setActiveTab ? (
                  <button
                    onClick={() => setActiveTab("clauses")}
                    className="text-xs text-foreground underline underline-offset-2 hover:text-primary transition-colors font-medium"
                  >
                    Show all {clausesTotal} clauses
                  </button>
                ) : (
                  <span className="text-xs text-muted-foreground">
                    {clausesRemaining} more in the Clauses tab
                  </span>
                )}
              </div>
            )}
          </>
        )}
      </motion.div>
    </div>
  );
}

/**
 * Shows the real uploaded/scanned file (image or PDF), not just the OCR'd
 * text — hand-written drafts never had a real file put into storage, so a
 * 404 from GET /contract/{id}/file just means there's nothing to show here.
 */
function OriginalDocumentCard({
  contractId,
  fileName,
}: {
  contractId: string;
  fileName?: string;
}) {
  const [status, setStatus] = useState<"loading" | "available" | "missing">(
    "loading"
  );
  const fileUrl = contractActions.getFileUrl(contractId);
  const extension = getFileExtension(fileName);
  const isImage = extension ? IMAGE_EXTENSIONS.includes(extension) : false;
  const isPdf = extension === "pdf";

  useEffect(() => {
    fetch(fileUrl, { method: "HEAD", credentials: "include" })
      .then((res) => setStatus(res.ok ? "available" : "missing"))
      .catch(() => setStatus("missing"));
  }, [fileUrl]);

  if (status !== "available" || (!isImage && !isPdf)) return null;

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2, delay: 0.17 }}
      className="p-5 border rounded-xl shadow-island bg-card"
    >
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-sm font-semibold flex items-center gap-2 text-foreground/80">
          <FileImageIcon className="size-4 text-muted-foreground" />
          Original Document
        </h3>
        <a
          href={fileUrl}
          target="_blank"
          rel="noreferrer"
          className="text-xs text-primary hover:text-primary/80 hover:underline flex items-center gap-1"
        >
          Open <ArrowSquareOutIcon className="size-3" />
        </a>
      </div>
      {isImage ? (
        <img
          src={fileUrl}
          alt={fileName || "Original scanned document"}
          className="w-full rounded-lg border object-contain max-h-96"
        />
      ) : (
        <iframe
          src={fileUrl}
          title={fileName || "Original document"}
          className="w-full h-96 rounded-lg border"
        />
      )}
    </motion.div>
  );
}

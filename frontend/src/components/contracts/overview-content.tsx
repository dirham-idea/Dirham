import {
  Calendar,
  Tag,
  AlertCircle,
  Clock,
  Shield,
  ShieldAlert,
  ShieldCheck,
  CheckCircle2,
  AlertTriangle,
  Info,
  ListIcon,
  Circle,
  FileImage,
  FileSearch,
  ExternalLink,
} from "lucide-react";
import { contractActions } from "@/actions/contracts";
import { formatDate } from "date-fns";
import { useState, useEffect } from "react";
import { motion } from "motion/react";

const STATUS_STYLES: Record<
  string,
  { label: string; dot: string; text: string; bg: string }
> = {
  draft: {
    label: "Draft",
    dot: "bg-slate-400",
    text: "text-slate-600 dark:text-slate-300",
    bg: "bg-slate-500/10",
  },
  under_review: {
    label: "Under review",
    dot: "bg-amber-500",
    text: "text-amber-700 dark:text-amber-400",
    bg: "bg-amber-500/10",
  },
  approved: {
    label: "Approved",
    dot: "bg-emerald-500",
    text: "text-emerald-700 dark:text-emerald-400",
    bg: "bg-emerald-500/10",
  },
  rejected: {
    label: "Rejected",
    dot: "bg-red-500",
    text: "text-red-700 dark:text-red-400",
    bg: "bg-red-500/10",
  },
  signed: {
    label: "Signed",
    dot: "bg-primary",
    text: "text-primary",
    bg: "bg-primary/10",
  },
  processing_failed: {
    label: "Processing failed",
    dot: "bg-orange-500",
    text: "text-orange-700 dark:text-orange-400",
    bg: "bg-orange-500/10",
  },
};

const IMAGE_EXTENSIONS = ["jpg", "jpeg", "png", "webp", "heic", "bmp", "tiff"];

function getFileExtension(fileName?: string): string | null {
  if (!fileName || !fileName.includes(".")) return null;
  return fileName.split(".").pop()?.toLowerCase() || null;
}

interface Clause {
  clause_id?: string;
  text?: string;
  content?: string;
  heading?: string;
  level?: number;
  type?: string;
  confidence?: number;
}

interface Risk {
  finding_id: string;
  finding_type: string;
  domain: string;
  severity: string;
  impact: string;
  confidence_score: number;
  title: string;
  description: string;
  affected_clauses: Array<{
    clause_id: string;
    heading?: string;
    excerpt?: string;
  }>;
  policy_violations?: Array<{
    policy_name: string;
    requirement: string;
    section?: string;
  }>;
  remediation_actions: Array<{
    action_type: string;
    description: string;
    priority: number;
  }>;
  business_consequence?: string;
  source: string;
}

interface Contract {
  _id?: string;
  file_name?: string;
  category?: string;
  created_at?: string;
  last_updated?: string;
  status?: string;
  risk_level?: string;
  version?: number;
  compliance_score?: number;
  risks?: Risk[];
  clauses?: Clause[];
}

interface OverviewContentProps {
  contract: Contract;
  setActiveTab?: (tabId: string) => void;
}

export function OverviewContent({
  contract,
  setActiveTab,
}: OverviewContentProps) {
  const [expandedRisks, setExpandedRisks] = useState<Set<string>>(new Set());
  const [showAllRisks, setShowAllRisks] = useState(false);

  const getSeverityColor = (severity: string) => {
    switch (severity?.toLowerCase()) {
      case "critical":
        return "bg-red-500/10 text-red-600 border-red-500/20";
      case "high":
        return "bg-orange-500/10 text-orange-600 border-orange-500/20";
      case "medium":
        return "bg-yellow-500/10 text-yellow-600 border-yellow-500/20";
      case "low":
        return "bg-blue-500/10 text-blue-600 border-blue-500/20";
      default:
        return "bg-muted text-muted-foreground border-border";
    }
  };

  const getSeverityIcon = (severity: string) => {
    switch (severity?.toLowerCase()) {
      case "critical":
        return <AlertCircle className="size-4" />;
      case "high":
        return <AlertTriangle className="size-4" />;
      case "medium":
        return <AlertCircle className="size-4" />;
      case "low":
        return <Circle className="size-4" />;
      default:
        return <Info className="size-4" />;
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

  // Group risks by severity
  const groupedRisks = contract.risks?.reduce((acc, risk) => {
    const severity = risk.severity.toLowerCase();
    if (!acc[severity]) {
      acc[severity] = [];
    }
    acc[severity].push(risk);
    return acc;
  }, {} as Record<string, Risk[]>);

  // Calculate risk stats
  const riskStats = {
    critical: groupedRisks?.critical?.length || 0,
    high: groupedRisks?.high?.length || 0,
    medium: groupedRisks?.medium?.length || 0,
    low: groupedRisks?.low?.length || 0,
  };

  const statusInfo =
    (contract.status && STATUS_STYLES[contract.status]) ||
    STATUS_STYLES.draft;
  const hasRisks = !!contract.risks && contract.risks.length > 0;
  const hasClauses = !!contract.clauses && contract.clauses.length > 0;

  return (
    <div className="space-y-6">
      {/* Document Header */}
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.2 }}
        className="p-6 border rounded-xl shadow-island bg-card"
      >
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="flex items-center gap-2 mb-2">
              <span
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold ${statusInfo.bg} ${statusInfo.text}`}
              >
                <span className={`size-1.5 rounded-full ${statusInfo.dot}`} />
                {statusInfo.label}
              </span>
              <span className="text-xs text-muted-foreground">
                Version {contract.version || 1}
              </span>
            </div>
            <h2 className="text-xl font-title font-semibold wrap-anywhere">
              {contract.file_name || "Untitled contract"}
            </h2>
            <div className="flex items-center gap-4 mt-2 text-sm text-muted-foreground">
              <span className="flex items-center gap-1.5">
                <Tag className="size-3.5" />
                {contract.category || "Uncategorized"}
              </span>
              <span className="flex items-center gap-1.5">
                <Calendar className="size-3.5" />
                {formatDate(
                  new Date(contract.created_at || ""),
                  "MMM d, yyyy"
                )}
              </span>
              <span className="flex items-center gap-1.5">
                <Clock className="size-3.5" />
                Updated {formatDate(new Date(contract.last_updated || ""), "MMM d")}
              </span>
            </div>
          </div>

          {contract.compliance_score !== undefined && (
            <div className="flex items-center gap-3 shrink-0">
              <div className="text-right">
                <div className="text-3xl font-title font-semibold leading-none">
                  {(contract.compliance_score * 100).toFixed(0)}
                  <span className="text-base text-muted-foreground">%</span>
                </div>
                <div className="text-xs text-muted-foreground mt-1">
                  {contract.compliance_score >= 0.9
                    ? "Excellent compliance"
                    : contract.compliance_score >= 0.7
                    ? "Good compliance"
                    : "Needs attention"}
                </div>
              </div>
              <div className="w-16 h-16 relative shrink-0">
                <svg viewBox="0 0 36 36" className="w-16 h-16 -rotate-90">
                  <circle
                    cx="18"
                    cy="18"
                    r="15.5"
                    fill="none"
                    strokeWidth="3"
                    className="stroke-muted"
                  />
                  <circle
                    cx="18"
                    cy="18"
                    r="15.5"
                    fill="none"
                    strokeWidth="3"
                    strokeLinecap="round"
                    className="stroke-primary transition-all"
                    strokeDasharray={`${
                      contract.compliance_score * 97.4
                    } 97.4`}
                  />
                </svg>
                <Shield className="size-5 text-primary absolute inset-0 m-auto" />
              </div>
            </div>
          )}
        </div>

        {/* Quick stat chips — wraps cleanly instead of leaving grid gaps
            when a contract has no risks or clauses yet. */}
        <div className="flex items-center gap-2 flex-wrap mt-4 pt-4 border-t border-border/60">
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-muted text-foreground/80">
            <ListIcon className="size-3.5 text-muted-foreground" />
            {hasClauses ? `${contract.clauses!.length} clauses` : "No clauses yet"}
          </span>
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-muted text-foreground/80">
            <ShieldAlert className="size-3.5 text-muted-foreground" />
            {hasRisks ? `${contract.risks!.length} risk findings` : "No risks found"}
          </span>
          {hasRisks && riskStats.critical > 0 && (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-red-500/10 text-red-700 dark:text-red-400">
              {riskStats.critical} critical
            </span>
          )}
          {hasRisks && riskStats.high > 0 && (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-orange-500/10 text-orange-700 dark:text-orange-400">
              {riskStats.high} high
            </span>
          )}
        </div>
      </motion.div>

      {contract._id && (
        <OriginalDocumentCard
          contractId={contract._id}
          fileName={contract.file_name}
        />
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
            <ShieldAlert className="size-4 text-muted-foreground" />
            Risk Analysis
          </h3>
          {hasRisks && (
            <span className="text-xs font-medium px-2 py-1 rounded-full bg-muted text-foreground/70">
              {contract.risks!.length} findings
            </span>
          )}
        </div>

        {!hasRisks ? (
          <div className="flex items-center gap-3 py-6 text-muted-foreground">
            <div className="size-9 rounded-full bg-emerald-500/10 flex items-center justify-center shrink-0">
              <ShieldCheck className="size-4 text-emerald-600 dark:text-emerald-400" />
            </div>
            <p className="text-sm">
              No compliance risks found in this contract yet.
            </p>
          </div>
        ) : (
          <>
              {/* Risk Breakdown Cards */}
              <div className="grid grid-cols-2 md:grid-cols-4 gap-2 mb-4">
                {Object.entries(groupedRisks || {}).map(([severity, risks]) => (
                  <div
                    key={severity}
                    className="p-3 rounded-lg border border-border/50 bg-muted/30"
                  >
                    <div className="flex items-center gap-2 mb-1">
                      {getSeverityIcon(severity)}
                      <span className="text-xs font-semibold capitalize text-foreground">
                        {severity}
                      </span>
                    </div>
                    <div className="text-xl font-bold text-primary">
                      {risks.length}
                    </div>
                  </div>
                ))}
              </div>

              {/* Top Risk Findings */}
              <div className="space-y-2">
                {(showAllRisks
                  ? contract.risks!
                  : contract.risks!.slice(0, 3)
                ).map((risk) => {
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
                                  {risk.severity.toUpperCase()}
                                </span>
                                <span className="text-xs text-muted-foreground">
                                  {risk.domain}
                                </span>
                              </div>
                              <h4 className="text-sm font-semibold mb-1 w-full text-start">
                                {risk.title}
                              </h4>
                              <p className="text-xs text-muted-foreground line-clamp-1 w-full text-start">
                                {risk.description}
                              </p>
                            </div>
                            <div className="flex items-center gap-2 shrink-0">
                              <span className="text-xs text-muted-foreground bg-muted px-1.5 py-0.5 rounded">
                                {(risk.confidence_score * 100).toFixed(0)}%
                              </span>
                              <span className="text-muted-foreground transition-transform text-xs">
                                {isExpanded ? "▼" : "▶"}
                              </span>
                            </div>
                          </div>
                        </div>
                      </button>

                      {isExpanded && (
                        <div className="px-3 pb-3 space-y-3 border-t border-border/50 animate-in slide-in-from-top-2">
                          {/* Affected Clauses */}
                          {risk.affected_clauses &&
                            risk.affected_clauses.length > 0 && (
                              <div>
                                <h5 className="text-xs font-semibold text-muted-foreground mb-1.5 uppercase">
                                  Affected Clauses
                                </h5>
                                <div className="space-y-1.5">
                                  {risk.affected_clauses.map((clause, idx) => (
                                    <div
                                      key={idx}
                                      className="p-2 bg-muted/30 rounded text-xs"
                                    >
                                      <span className="font-medium">
                                        Clause {clause.clause_id}
                                      </span>
                                      {clause.heading && `: ${clause.heading}`}
                                      {clause.excerpt && ` - ${clause.excerpt}`}
                                    </div>
                                  ))}
                                </div>
                              </div>
                            )}

                          {/* Policy Violations */}
                          {risk.policy_violations &&
                            risk.policy_violations.length > 0 && (
                              <div>
                                <h5 className="text-xs font-semibold text-muted-foreground mb-1.5 uppercase">
                                  Policy Violations
                                </h5>
                                <div className="space-y-1.5">
                                  {risk.policy_violations.map(
                                    (violation, idx) => (
                                      <div
                                        key={idx}
                                        className="p-2 bg-yellow-500/10 rounded text-xs border border-yellow-500/20"
                                      >
                                        <div className="font-medium text-yellow-700 dark:text-yellow-400">
                                          {violation.policy_name}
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

                          {/* Remediation Actions */}
                          {risk.remediation_actions &&
                            risk.remediation_actions.length > 0 && (
                              <div>
                                <h5 className="text-xs font-semibold text-muted-foreground mb-1.5 uppercase">
                                  Recommended Actions
                                </h5>
                                <div className="space-y-1.5">
                                  {risk.remediation_actions
                                    .sort((a, b) => a.priority - b.priority)
                                    .map((action, idx) => (
                                      <div
                                        key={idx}
                                        className="flex items-start gap-2 p-2 bg-blue-500/10 rounded text-xs border border-blue-500/20"
                                      >
                                        <CheckCircle2 className="size-3 text-blue-600 mt-0.5 shrink-0" />
                                        <div className="flex-1">
                                          <div className="font-medium text-blue-700 dark:text-blue-400">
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
                          <div>
                            <h5 className="text-xs font-semibold text-muted-foreground mb-1.5 uppercase">
                              Business Impact
                            </h5>
                            <div className="p-2 bg-red-500/10 rounded text-xs border border-red-500/20 text-red-700 dark:text-red-400">
                              {risk.business_consequence}
                            </div>
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
              {contract.risks!.length > 3 && (
                <div className="text-center pt-2">
                  <button
                    onClick={() => setShowAllRisks(!showAllRisks)}
                    className="text-xs text-primary hover:text-primary/80 hover:underline transition-colors font-medium font-title"
                  >
                    {showAllRisks
                      ? "Show less"
                      : `+${contract.risks!.length - 3} more risk findings`}
                  </button>
                </div>
              )}
          </>
        )}
      </motion.div>

      {/* Clauses Preview */}
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.2, delay: 0.2 }}
        className="p-5 border rounded-xl shadow-island bg-card"
      >
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-semibold flex items-center gap-2 text-foreground/80">
            <ListIcon className="size-4 text-muted-foreground" />
            Contract Clauses
          </h3>
          {hasClauses && (
            <span className="text-xs font-medium px-2 py-1 rounded-full bg-muted text-foreground/70">
              {contract.clauses!.length} total
            </span>
          )}
        </div>

        {!hasClauses ? (
          <div className="flex items-center gap-3 py-6 text-muted-foreground">
            <div className="size-9 rounded-full bg-muted flex items-center justify-center shrink-0">
              <FileSearch className="size-4 text-muted-foreground" />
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
                {contract.clauses!.slice(0, 4).map((clause) => (
                  <div key={clause.clause_id}>
                    <div className="flex items-start gap-2">
                      <div className="flex-1 min-w-0">
                        {clause.heading && (
                          <h4 className="text-xs font-bold mb-1 text-foreground/80">
                            #{clause.clause_id} {clause.heading}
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
              {contract.clauses!.length > 6 && (
                <div className="mt-3 text-center">
                  {setActiveTab ? (
                    <button
                      onClick={() => setActiveTab("clauses")}
                      className="text-xs text-primary hover:text-primary/80 hover:underline transition-colors font-medium"
                    >
                      +{contract.clauses!.length - 6} more clauses →
                    </button>
                  ) : (
                    <span className="text-xs text-muted-foreground">
                      +{contract.clauses!.length - 6} more clauses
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
          <FileImage className="size-4 text-muted-foreground" />
          Original Document
        </h3>
        <a
          href={fileUrl}
          target="_blank"
          rel="noreferrer"
          className="text-xs text-primary hover:text-primary/80 hover:underline flex items-center gap-1"
        >
          Open <ExternalLink className="size-3" />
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

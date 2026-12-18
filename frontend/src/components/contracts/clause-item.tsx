import { ScalesIcon, SparkleIcon, WarningIcon } from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { motion } from "motion/react";
import { findingsForClause, type Clause, type ComplianceFinding } from "@/actions/contracts";
import { articleLabel } from "@/actions/drafting";

interface ClauseItemProps {
  clause: Clause;
  index: number;
  findings: ComplianceFinding[];
  onRegenerateClick?: (clause: Clause) => void;
  // True when this is the clause a risk finding deep-linked to (FR-UI-03) —
  // rings it briefly so the jump is visible, not just a silent scroll.
  highlighted?: boolean;
  fromTemplate?: boolean;
}

const SEVERITY_ORDER = ["critical", "high", "medium", "low", "info"];

function worstSeverity(findings: ComplianceFinding[]): string | null {
  for (const level of SEVERITY_ORDER) {
    if (findings.some((f) => f.severity === level)) return level;
  }
  return null;
}

const SEVERITY_BADGE: Record<string, string> = {
  critical: "bg-red-500/10 text-red-600",
  high: "bg-orange-500/10 text-orange-600",
  medium: "bg-yellow-500/10 text-yellow-600",
  low: "bg-blue-500/10 text-blue-600",
};

export function ClauseItem({
  clause,
  index,
  findings,
  onRegenerateClick,
  highlighted,
  fromTemplate = false,
}: ClauseItemProps) {
  const all = findingsForClause(findings, clause.clause_id);
  // Findings an edit already fixed stay on record, but ask for nothing more.
  const clauseFindings = all.filter((f) => f.addressed_in_version == null);
  const fixedIn = all.find((f) => f.addressed_in_version != null)?.addressed_in_version;
  const severity = worstSeverity(clauseFindings);

  return (
    <motion.div
      id={clause.clause_id ? `clause-${clause.clause_id}` : undefined}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, delay: index * 0.05 }}
      className={`group p-4 bg-muted/50 rounded-lg border transition-all relative ${
        highlighted
          ? "border-primary ring-2 ring-primary/40"
          : "border-border/50 hover:border-primary/30"
      }`}
    >
      <div className="flex items-start justify-between mb-2">
        <div className="flex items-center gap-2 flex-1">
          <span className="text-sm font-title text-muted-foreground font-bold">
            #{index + 1} {clause.heading}
          </span>
          {clause.articles?.map((a) => (
            <span
              key={a.article_id}
              className="text-[10px] font-medium px-1.5 py-0.5 rounded-full bg-blue-500/10 text-blue-700"
            >
              {articleLabel(a.article_id)}
            </span>
          ))}
          {clause.type && (
            <span className="text-xs font-medium px-2 py-1 rounded bg-primary/10 text-primary">
              {clause.type}
            </span>
          )}
          {severity && (
            <motion.div
              initial={{ scale: 0 }}
              animate={{ scale: 1 }}
              transition={{ type: "spring", stiffness: 200, damping: 15 }}
              className={`flex items-center gap-1 text-xs font-medium px-2 py-1 rounded capitalize ${SEVERITY_BADGE[severity]}`}
            >
              <WarningIcon className="size-3" />
              {severity} · {clauseFindings.length}{" "}
              {clauseFindings.length === 1 ? "finding" : "findings"}
            </motion.div>
          )}
        </div>
        {fixedIn != null && clauseFindings.length === 0 && (
          <span className="text-xs font-medium px-2 py-1 rounded bg-green-500/10 text-green-700">
            Corrigé en v{fixedIn}
          </span>
        )}
        {clause.confidence && (
          <span className="text-xs text-muted-foreground">
            Confidence: {(clause.confidence * 100).toFixed(1)}%
          </span>
        )}
      </div>
      <p className="text-sm whitespace-pre-wrap mb-3" dir="auto">
        {clause.content || clause.text || ""}
      </p>

      {/* AI Regenerate — only offered when there's a real finding to fix */}
      <motion.div
        initial={{ opacity: 0, height: 0 }}
        animate={{ opacity: severity ? 1 : 0, height: severity ? "auto" : 0 }}
        transition={{ duration: 0.2 }}
        className="overflow-hidden"
      >
        {severity && (
          <Button
            variant="outline"
            size="sm"
            onClick={() => onRegenerateClick?.(clause)}
            className="w-full border-primary/20 hover:bg-primary/10 hover:border-primary/40 group/btn"
          >
            {fromTemplate ? (
              <>
                <ScalesIcon className="size-4 mr-2" />
                Corriger depuis le modèle
              </>
            ) : (
              <>
                <SparkleIcon className="size-4 mr-2 text-primary" />
                Regenerate with AI
              </>
            )}
          </Button>
        )}
      </motion.div>
    </motion.div>
  );
}

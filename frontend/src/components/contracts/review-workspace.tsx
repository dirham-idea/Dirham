import { useEffect, useMemo, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  ArrowsClockwiseIcon,
  CheckCircleIcon,
  CircleNotchIcon,
  GavelIcon,
  NotePencilIcon,
  PlusCircleIcon,
  ScalesIcon,
  SealCheckIcon,
  SparkleIcon,
  WarningCircleIcon,
  WarningIcon,
  XIcon,
} from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import {
  contractActions,
  type Clause,
  type ComplianceFinding,
  type ContractDocument,
  type LawReference,
  type LawSliceArticle,
} from "@/actions/contracts";
import { invalidateContract, useContractLaw, useRegenerateClause, useUpdateClause } from "@/actions/hooks/use-contracts";
import { useAiActionsDisabled } from "@/actions/hooks/use-health";
import { extractErrorMessage, getVersionConflict } from "@/actions/api";
import { articleNumber, langProps, lawIdLabel } from "@/components/contracts/law-citation";
import { ViewJoPageButton } from "@/components/law/jo-page-viewer";
import { inlineWordDiff, type DiffPart } from "@/lib/word-diff";
import { cn } from "@/lib/utils";
import type { ArticleText } from "@/actions/drafting";
import { LawChip } from "@/components/drafting/law-chip";
import { ContractPaper, PaperClause, PaperText, articleTexts } from "@/components/document/contract-paper";

// ─── Grouping ───────────────────────────────────────────────────────────────
// The check runs several agents, so one bad clause often carries two or three
// findings saying the same thing (the compliance agent's, the legal review's
// verdict, a tariff remark). The reviewer fixes a clause, not a finding: the
// workspace shows one entry per clause, with every finding on it inside.

const SEVERITY_ORDER = ["critical", "high", "medium", "low", "info"] as const;
const rank = (s: string) => {
  const i = SEVERITY_ORDER.indexOf(s as (typeof SEVERITY_ORDER)[number]);
  return i === -1 ? SEVERITY_ORDER.length : i;
};

const SEVERITY_LABEL: Record<string, string> = {
  critical: "Critical",
  high: "High",
  medium: "Medium",
  low: "Low",
  info: "Info",
};
const SEVERITY_PILL: Record<string, string> = {
  critical: "bg-red-500/10 text-red-700",
  high: "bg-orange-500/10 text-orange-700",
  medium: "bg-yellow-500/10 text-yellow-700",
  low: "bg-blue-500/10 text-blue-700",
  info: "bg-muted text-muted-foreground",
};
const SEVERITY_RULE: Record<string, string> = {
  critical: "border-s-red-500",
  high: "border-s-orange-500",
  medium: "border-s-yellow-500",
  low: "border-s-blue-500",
  info: "border-s-border",
};

const VERDICT: Record<string, { label: string; className: string }> = {
  void: { label: "Void under the law", className: "bg-red-500/10 text-red-700" },
  reducible_by_judge: { label: "A judge can reduce it", className: "bg-orange-500/10 text-orange-700" },
  missing_mandatory: { label: "Missing what the law requires", className: "bg-orange-500/10 text-orange-700" },
};

interface Group {
  key: string;
  clause?: Clause;
  // The clause after it, whose heading a PDF sometimes leaves at its end.
  next?: Clause;
  clauseIndex: number;
  findings: ComplianceFinding[];
  severity: string;
  fixed: boolean;
  fixedIn?: number | null;
}

function groupFindings(findings: ComplianceFinding[], clauses: Clause[]): Group[] {
  const byId = new Map(clauses.map((c, i) => [String(c.clause_id), { clause: c, index: i }]));
  const groups = new Map<string, Group>();
  for (const f of findings) {
    const clauseId = f.affected_clauses?.find((a) => byId.has(String(a.clause_id)))?.clause_id;
    const key = clauseId != null ? `clause:${clauseId}` : `contract:${f.finding_id}`;
    const hit = clauseId != null ? byId.get(String(clauseId)) : undefined;
    const g = groups.get(key) ?? {
      key,
      clause: hit?.clause,
      next: hit ? clauses[hit.index + 1] : undefined,
      clauseIndex: hit?.index ?? Number.MAX_SAFE_INTEGER,
      findings: [],
      severity: "info",
      fixed: true,
    };
    g.findings.push(f);
    groups.set(key, g);
  }
  for (const g of groups.values()) {
    g.findings.sort((a, b) => rank(a.severity) - rank(b.severity));
    g.severity = g.findings[0].severity;
    g.fixed = g.findings.every((f) => !!f.addressed_in_version);
    g.fixedIn = g.fixed ? Math.max(...g.findings.map((f) => f.addressed_in_version ?? 0)) : null;
  }
  return [...groups.values()].sort(
    (a, b) => rank(a.severity) - rank(b.severity) || a.clauseIndex - b.clauseIndex
  );
}

// The finding that explains the clause best: the agents' plain-language
// finding before the legal review's terse verdict ("Void under the law: …").
function headline(g: Group): ComplianceFinding {
  return (
    g.findings.find((f) => f.source !== "legal_reasoning_agent" && f.source !== "law_checklist") ?? g.findings[0]
  );
}

function headlineTitle(f: ComplianceFinding): string {
  if (/^Void under the law:/i.test(f.title)) return "This clause is void under the law";
  if (/^Reducible by (a )?judge:/i.test(f.title)) return "A judge can reduce this clause";
  return f.title;
}

function verdictOf(g: Group) {
  const v = g.findings.find((f) => f.legal_verdict && VERDICT[f.legal_verdict])?.legal_verdict;
  return v ? VERDICT[v] : null;
}

function proposalOf(g: Group): string | null {
  return g.findings.find((f) => !f.addressed_in_version && f.proposed_text?.trim())?.proposed_text ?? null;
}

function lawRefsOf(g: Group): LawReference[] {
  const seen = new Map<string, LawReference>();
  for (const f of g.findings) {
    for (const r of f.law_references ?? []) {
      if (!seen.has(r.article_id) || (!seen.get(r.article_id)?.quote && r.quote)) seen.set(r.article_id, r);
    }
  }
  return [...seen.values()];
}

// ─── Clause text ────────────────────────────────────────────────────────────
// Text extracted from a PDF keeps the PDF's line wraps. Rejoin wrapped lines
// for reading (a line that doesn't end a sentence continues on the next),
// keeping real paragraph breaks and list items.
function reflow(text: string): string {
  return text
    .replace(/\r/g, "")
    .replace(/([^\n.:;!?»"])\n(?=[^\n\-•–—*\d])/g, "$1 ")
    .replace(/[ \t]+/g, " ")
    .trim();
}

const ARTICLE_LINE = /^(article|art\.|chapitre|titre|المادة|الفصل)\b/i;

/** The clause as a document shows it: its own title line ("Article 3 —
 * Utilisation des données") as the title, and without the next clause's
 * heading that a PDF layout sometimes leaves at the end. */
function presentClause(clause: Clause, next?: Clause) {
  let lines = (clause.text || clause.content || "").replace(/\r/g, "").split("\n");
  let title = clause.heading || "";
  const first = lines[0]?.trim() ?? "";
  if (ARTICLE_LINE.test(first)) {
    title = first;
    lines = lines.slice(1);
  }
  const last = lines[lines.length - 1]?.trim();
  if (next?.heading && last && last === next.heading.trim()) lines = lines.slice(0, -1);
  return { title, body: reflow(lines.join("\n")) };
}

function clauseLabel(clause?: Clause): string {
  if (!clause) return "Whole contract";
  const id = clause.clause_id;
  if (id === "0") return clause.heading || "Preamble";
  return `Art. ${id}${clause.heading ? ` · ${clause.heading}` : ""}`;
}

// A word diff of a heavy rewrite alternates one-word keeps and changes,
// which no one can read. Short kept runs between two changes are folded
// into the change, then each run of changes reads as "old phrase" struck
// through, followed by "new phrase".
function readableRedline(before: string, after: string): { parts: DiffPart[]; kept: number } {
  const raw = inlineWordDiff(before, after);
  const folded: DiffPart[] = [];
  raw.forEach((p, i) => {
    const between = i > 0 && i < raw.length - 1 && raw[i - 1].kind !== "same" && raw[i + 1].kind !== "same";
    const words = p.text.trim().split(/\s+/).filter(Boolean).length;
    if (p.kind === "same" && between && words < 4) {
      folded.push({ kind: "removed", text: p.text }, { kind: "added", text: p.text });
    } else folded.push({ ...p });
  });
  const out: DiffPart[] = [];
  let removed = "";
  let added = "";
  const flush = () => {
    const lead = /^\s/.test(removed + added) ? " " : "";
    if (lead) out.push({ kind: "same", text: lead });
    if (removed.trim()) out.push({ kind: "removed", text: removed.trim() });
    if (removed.trim() && added.trim()) out.push({ kind: "same", text: " " });
    if (added.trim()) out.push({ kind: "added", text: added.trim() });
    if (/\s$/.test(removed + added)) out.push({ kind: "same", text: " " });
    removed = "";
    added = "";
  };
  for (const p of folded) {
    if (p.kind === "removed") removed += p.text;
    else if (p.kind === "added") added += p.text;
    else {
      flush();
      out.push(p);
    }
  }
  flush();
  const keptChars = out.filter((p) => p.kind === "same").reduce((n, p) => n + p.text.trim().length, 0);
  return { parts: out, kept: keptChars / Math.max(1, before.length) };
}

// ─── Workspace ──────────────────────────────────────────────────────────────

interface ReviewWorkspaceProps {
  contract: ContractDocument;
  canEdit: boolean;
  onOpenLawArticle: (articleId: string) => void;
  onEditText: () => void;
  /** A clause to jump to, from a link elsewhere on the page. */
  focusClauseId?: string | null;
}

export function ReviewWorkspace({ contract, canEdit, onOpenLawArticle, onEditText, focusClauseId }: ReviewWorkspaceProps) {
  const contractId = contract._id;
  const clauses = useMemo(() => contract.clauses ?? [], [contract.clauses]);
  const findings = useMemo(() => contract.risks ?? [], [contract.risks]);
  const groups = useMemo(() => groupFindings(findings, clauses), [findings, clauses]);
  const checked = contract.risks != null && contract.compliance?.status !== "pending";

  const { data: law } = useContractLaw(contractId, checked);
  const articles = useMemo(
    () => new Map((law?.articles ?? []).map((a) => [a.article_id, a])),
    [law?.articles]
  );
  const lawArticles = useMemo(() => articleTexts(law?.articles), [law?.articles]);

  const [view, setView] = useState<"open" | "fixed">("open");
  const openGroups = groups.filter((g) => !g.fixed);
  const fixedGroups = groups.filter((g) => g.fixed);
  const shown = view === "open" ? openGroups : fixedGroups;

  const [selected, setSelected] = useState<string | null>(null);
  const current = groups.find((g) => g.key === selected) ?? null;

  // Start on the worst open clause, and move on when the selected one is fixed.
  useEffect(() => {
    if (current && !current.fixed && view === "open") return;
    if (view === "open" && openGroups[0]) setSelected(openGroups[0].key);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [groups]);

  const groupByClause = useMemo(() => {
    const m = new Map<string, Group>();
    for (const g of groups) if (g.clause?.clause_id != null) m.set(String(g.clause.clause_id), g);
    return m;
  }, [groups]);

  const panelRef = useRef<HTMLDivElement>(null);
  const select = (key: string, from: "doc" | "panel") => {
    const g = groups.find((x) => x.key === key);
    if (g) setView(g.fixed ? "fixed" : "open");
    setSelected(key);
    requestAnimationFrame(() => {
      if (from === "doc") {
        panelRef.current
          ?.querySelector(`[data-group="${CSS.escape(key)}"]`)
          ?.scrollIntoView({ behavior: "smooth", block: "nearest" });
      } else if (g?.clause) {
        document
          .getElementById(`doc-clause-${g.clause.clause_id}`)
          ?.scrollIntoView({ behavior: "smooth", block: "center" });
      }
    });
  };

  useEffect(() => {
    if (!focusClauseId) return;
    const g = groupByClause.get(String(focusClauseId));
    if (g) select(g.key, "panel");
    else
      document.getElementById(`doc-clause-${focusClauseId}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusClauseId]);

  const totalFindings = findings.length;
  const fixedFindings = findings.filter((f) => f.addressed_in_version).length;
  const openBySeverity = SEVERITY_ORDER.map((s) => ({
    s,
    n: findings.filter((f) => !f.addressed_in_version && f.severity === s).length,
  })).filter((x) => x.n > 0);

  return (
    <div className="flex flex-col gap-4">
      <ReviewHeader
        contract={contract}
        checked={checked}
        openClauses={openGroups.filter((g) => g.clause).length}
        openMissing={openGroups.filter((g) => !g.clause).length}
        fixedClauses={fixedGroups.length}
        totalFindings={totalFindings}
        fixedFindings={fixedFindings}
        openBySeverity={openBySeverity}
        canEdit={canEdit}
      />

      <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,1.7fr)_minmax(22rem,1fr)] gap-4 items-start">
        {/* The contract, as a sheet of paper: the same view as drafting */}
        <div className="bg-card border rounded-xl shadow-island" aria-label="Contract text">
          {clauses.length === 0 ? (
            <p className="p-10 text-center text-sm text-muted-foreground">
              No clauses yet. Once the contract is read, its clauses show here.
            </p>
          ) : (
            <ContractPaper
              title={contract.file_name || "Contrat"}
              meta={`${clauses.length} clauses · v${contract.version}`}
            >
              {clauses.map((clause, i) => {
                const g = groupByClause.get(String(clause.clause_id));
                return (
                  <DocClause
                    key={clause.clause_id ?? i}
                    clause={clause}
                    next={clauses[i + 1]}
                    group={g}
                    active={!!g && g.key === selected}
                    onSelect={() => g && select(g.key, "doc")}
                    lawArticles={lawArticles}
                  />
                );
              })}
            </ContractPaper>
          )}
        </div>

        {/* Findings and fixes */}
        <aside
          ref={panelRef}
          className="xl:sticky xl:top-2 xl:max-h-[calc(100vh-7rem)] xl:overflow-y-auto flex flex-col gap-3 pe-1"
          aria-label="Findings"
        >
          {!checked ? (
            <div className="bg-card border rounded-xl shadow-island p-6 text-center">
              <ScalesIcon className="size-8 mx-auto mb-3 text-muted-foreground" />
              <p className="text-sm font-medium">Not checked yet</p>
              <p className="text-sm text-muted-foreground mt-1">
                Run the compliance check above: each finding then shows here, next to its clause, with a fix.
              </p>
            </div>
          ) : (
            <>
              <div className="flex items-center gap-1 p-1 rounded-full bg-card border shadow-island self-start" role="tablist">
                {(
                  [
                    ["open", `To fix`, openGroups.length],
                    ["fixed", `Fixed`, fixedGroups.length],
                  ] as const
                ).map(([id, label, n]) => (
                  <button
                    key={id}
                    role="tab"
                    aria-selected={view === id}
                    onClick={() => setView(id)}
                    className={cn(
                      "px-3.5 py-1.5 rounded-full text-sm font-medium transition-colors",
                      view === id ? "bg-foreground text-background" : "text-muted-foreground hover:text-foreground"
                    )}
                  >
                    {label} <span className="tabular-nums opacity-70">{n}</span>
                  </button>
                ))}
              </div>

              {shown.length === 0 ? (
                <div className="bg-card border rounded-xl shadow-island p-6 text-center">
                  {view === "open" ? (
                    <>
                      <SealCheckIcon className="size-8 mx-auto mb-3 text-green-700" />
                      <p className="text-sm font-medium">
                        {totalFindings === 0 ? "The check found nothing to fix" : "Every finding has a fix applied"}
                      </p>
                      <p className="text-sm text-muted-foreground mt-1">
                        {totalFindings === 0
                          ? "A qualified lawyer still makes the decision."
                          : "Re-check the contract to confirm the new wording holds."}
                      </p>
                    </>
                  ) : (
                    <p className="text-sm text-muted-foreground">No fixes applied yet.</p>
                  )}
                </div>
              ) : (
                shown.map((g) => (
                  <FindingCard
                    key={g.key}
                    contract={contract}
                    group={g}
                    expanded={g.key === selected}
                    onToggle={() => select(g.key, "panel")}
                    articles={articles}
                    canEdit={canEdit}
                    onOpenLawArticle={onOpenLawArticle}
                    onEditText={onEditText}
                  />
                ))
              )}
            </>
          )}
        </aside>
      </div>
    </div>
  );
}

// ─── Header: where the review stands ────────────────────────────────────────

function ReviewHeader({
  contract,
  checked,
  openClauses,
  openMissing,
  fixedClauses,
  totalFindings,
  fixedFindings,
  openBySeverity,
  canEdit,
}: {
  contract: ContractDocument;
  checked: boolean;
  openClauses: number;
  openMissing: number;
  fixedClauses: number;
  totalFindings: number;
  fixedFindings: number;
  openBySeverity: { s: string; n: number }[];
  canEdit: boolean;
}) {
  const queryClient = useQueryClient();
  const [starting, setStarting] = useState(false);
  const stale = contract.compliance?.status === "stale";
  // A check that stopped (model down, worker restart) can be run again.
  const failed = contract.compliance?.status === "failed";
  const pct = totalFindings ? Math.round((fixedFindings / totalFindings) * 100) : 0;

  const recheck = async () => {
    setStarting(true);
    try {
      await contractActions.startComplianceCheck(contract._id, contract.compliance?.policy_ids ?? undefined);
      invalidateContract(queryClient, contract._id);
    } catch (e) {
      toast.error(extractErrorMessage(e) || "Couldn't start the check");
    } finally {
      setStarting(false);
    }
  };

  if (!checked) return null;

  const parts = [
    openClauses ? `${openClauses} ${openClauses === 1 ? "clause" : "clauses"} to fix` : "",
    openMissing ? `${openMissing} ${openMissing === 1 ? "element" : "elements"} missing` : "",
  ].filter(Boolean);
  const title =
    totalFindings === 0
      ? "No findings"
      : parts.length === 0
        ? "Every finding has a fix applied"
        : `${parts.join(" and ")} before signing`;

  return (
    <div className="bg-card border rounded-xl shadow-island p-5 flex flex-col gap-4 md:flex-row md:items-center">
      <div className="flex-1 min-w-0 flex flex-col gap-2">
        <h2 className="font-title text-lg font-bold text-balance">{title}</h2>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {openBySeverity.map(({ s, n }) => (
            <span key={s} className={cn("inline-flex items-center gap-1 px-2 py-0.5 rounded-full font-medium tabular-nums", SEVERITY_PILL[s])}>
              {n} {SEVERITY_LABEL[s].toLowerCase()}
            </span>
          ))}
          {fixedClauses > 0 && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full font-medium bg-green-500/10 text-green-700 tabular-nums">
              <CheckCircleIcon className="size-3.5" weight="fill" />
              {fixedClauses} fixed
            </span>
          )}
          <span className="text-muted-foreground">Decision support for a lawyer, not legal advice.</span>
        </div>
        {totalFindings > 0 && (
          <div className="flex items-center gap-3">
            <div
              className="h-1.5 flex-1 max-w-md rounded-full bg-muted overflow-hidden"
              role="progressbar"
              aria-valuenow={pct}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-label="Findings fixed"
            >
              <div className="h-full rounded-full bg-linear-to-r from-primary to-secondary transition-all" style={{ width: `${pct}%` }} />
            </div>
            <span className="text-xs text-muted-foreground tabular-nums">
              {fixedFindings} of {totalFindings} findings fixed
            </span>
          </div>
        )}
      </div>
      {(stale || failed || fixedClauses > 0) && (
        <div className="flex flex-col items-start md:items-end gap-1 md:max-w-xs">
          <Button
            onClick={recheck}
            disabled={starting || !canEdit || !(stale || failed)}
            title={
              !canEdit ? "Requires Editor role or higher" : !(stale || failed) ? "Nothing changed since the last check" : undefined
            }
          >
            {starting ? <CircleNotchIcon className="size-4 animate-spin" /> : <ArrowsClockwiseIcon className="size-4" />}
            {failed ? "Run the check again" : "Re-check the contract"}
          </Button>
          {failed ? (
            <span className="text-xs text-orange-700 md:text-end text-pretty">
              The last check stopped: {contract.compliance?.error || "no reason given"}. The findings shown are from the check
              before it.
            </span>
          ) : (
            <span className="text-xs text-muted-foreground">Confirms the fixes against the law.</span>
          )}
        </div>
      )}
    </div>
  );
}

// ─── One clause in the document ─────────────────────────────────────────────

function DocClause({
  clause,
  next,
  group,
  active,
  onSelect,
  lawArticles,
}: {
  clause: Clause;
  next?: Clause;
  group?: Group;
  active: boolean;
  onSelect: () => void;
  lawArticles: Record<string, ArticleText>;
}) {
  const { title, body } = presentClause(clause, next);
  const flagged = !!group && !group.fixed;
  return (
    <PaperClause
      id={`doc-clause-${clause.clause_id}`}
      heading={title || clauseLabel(clause)}
      rule={flagged ? SEVERITY_RULE[group.severity] : group?.fixed ? "border-s-green-500" : undefined}
      active={active}
      onSelect={group ? onSelect : undefined}
      margin={group && <FindingNote group={group} active={active} onSelect={onSelect} lawArticles={lawArticles} />}
    >
      {body && <PaperText className="font-serif">{body}</PaperText>}
    </PaperClause>
  );
}

/** What the check says about a clause, in its margin: the same note as the
 * drafting page's. The full finding and its fix open in the side panel. */
function FindingNote({
  group,
  active,
  onSelect,
  lawArticles,
}: {
  group: Group;
  active: boolean;
  onSelect: () => void;
  lawArticles: Record<string, ArticleText>;
}) {
  if (group.fixed) {
    return (
      <div className="flex gap-2 text-xs">
        <CheckCircleIcon weight="fill" className="size-4 shrink-0 text-green-700" />
        <span className="font-medium leading-4 text-green-700">
          Corrigée{group.fixedIn ? ` en v${group.fixedIn}` : ""}
        </span>
      </div>
    );
  }
  const f = headline(group);
  const serious = group.severity === "critical" || group.severity === "high";
  const Icon = serious ? WarningCircleIcon : WarningIcon;
  return (
    <div
      role="button"
      tabIndex={0}
      onClick={onSelect}
      onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), onSelect())}
      className={cn(
        "cursor-pointer text-start rounded-lg p-3 flex flex-col gap-1.5 text-xs transition-shadow",
        serious ? "bg-red-500/10" : "bg-amber-500/10",
        active && (serious ? "ring-2 ring-red-500/40" : "ring-2 ring-amber-500/40"),
      )}
    >
      <span className={cn("flex gap-1.5 font-semibold leading-4", serious ? "text-red-700" : "text-amber-700")}>
        <Icon weight="fill" className="size-4 shrink-0" />
        <span className="text-pretty">
          {headlineTitle(f)}
          {group.findings.length > 1 && <span className="font-normal opacity-75"> · {group.findings.length}</span>}
        </span>
      </span>
      {f.business_consequence && (
        <span className="text-foreground/80 leading-relaxed text-pretty line-clamp-3">{f.business_consequence}</span>
      )}
      {lawRefsOf(group).length > 0 && (
        <span className="flex flex-wrap gap-1">
          {lawRefsOf(group).map((r) => (
            <LawChip key={r.article_id} articleId={r.article_id} quote={r.quote} articles={lawArticles} tone="danger" />
          ))}
        </span>
      )}
    </div>
  );
}

// ─── One clause's findings, the law and the fix ─────────────────────────────

function FindingCard({
  contract,
  group,
  expanded,
  onToggle,
  articles,
  canEdit,
  onOpenLawArticle,
  onEditText,
}: {
  contract: ContractDocument;
  group: Group;
  expanded: boolean;
  onToggle: () => void;
  articles: Map<string, LawSliceArticle>;
  canEdit: boolean;
  onOpenLawArticle: (articleId: string) => void;
  onEditText: () => void;
}) {
  const main = headline(group);
  const verdict = verdictOf(group);
  const others = group.findings.filter(
    (f) => f !== main && !/^(Void under the law|Reducible by|Missing a mandatory element):/i.test(f.title)
  );
  const refs = lawRefsOf(group);
  const steps = group.findings.flatMap((f) => f.remediation_actions ?? []).sort((a, b) => a.priority - b.priority);
  const uniqueSteps = [...new Map(steps.map((s) => [s.description, s])).values()].slice(0, 3);

  return (
    <section
      data-group={group.key}
      className={cn(
        "bg-card border rounded-xl shadow-island transition-shadow scroll-mt-2",
        expanded && "ring-2 ring-primary/40"
      )}
    >
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={expanded}
        className="w-full text-start p-4 flex flex-col gap-1.5 rounded-xl focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-orange-700/40"
      >
        <div className="flex flex-wrap items-center gap-1.5">
          {group.fixed ? (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-green-500/10 text-green-700">
              <CheckCircleIcon className="size-3.5" weight="fill" />
              Fixed{group.fixedIn ? ` in v${group.fixedIn}` : ""}
            </span>
          ) : (
            <span className={cn("inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium", SEVERITY_PILL[group.severity])}>
              <WarningIcon className="size-3.5" weight="bold" />
              {SEVERITY_LABEL[group.severity]}
            </span>
          )}
          {verdict && !group.fixed && (
            <span className={cn("inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium", verdict.className)}>
              <GavelIcon className="size-3.5" />
              {verdict.label}
            </span>
          )}
          <span className="text-xs text-muted-foreground truncate min-w-0" dir="auto">
            {clauseLabel(group.clause)}
          </span>
        </div>
        <h3 className="text-sm font-semibold leading-snug text-pretty" dir="auto">
          {headlineTitle(main)}
        </h3>
        {!expanded && (
          <p className="text-xs text-muted-foreground line-clamp-1" dir="auto">
            {main.description}
          </p>
        )}
      </button>

      {expanded && (
        <div className="px-4 pb-4 flex flex-col gap-4">
          <ReadMore text={main.description} />

          {group.fixed ? (
            <div className="flex items-start gap-2 p-3 rounded-lg bg-green-500/10 text-green-700 text-sm">
              <CheckCircleIcon className="size-4 mt-0.5 shrink-0" weight="fill" />
              <span>
                The clause was rewritten{group.fixedIn ? ` in v${group.fixedIn}` : ""}. Re-check the contract to confirm the new
                wording holds.
              </span>
            </div>
          ) : group.clause ? (
            <ClauseFix contract={contract} group={group} canEdit={canEdit} steps={uniqueSteps.map((s) => s.description)} />
          ) : (
            <div className="flex flex-col gap-2 p-3 rounded-lg border bg-muted/20">
              <p className="text-xs font-medium text-muted-foreground flex items-center gap-1.5">
                <PlusCircleIcon className="size-4" />
                Missing from the contract
              </p>
              <p className="text-sm text-pretty" dir="auto">
                {uniqueSteps[0]?.description ??
                  "The law requires the contract to contain this. Add a clause that covers it."}
              </p>
              <Button
                variant="outline"
                size="sm"
                className="self-start"
                onClick={onEditText}
                disabled={!canEdit}
                title={!canEdit ? "Requires Editor role or higher" : undefined}
              >
                <NotePencilIcon className="size-4" />
                Add it in the text
              </Button>
            </div>
          )}

          {refs.length > 0 && (
            <div className="flex flex-col gap-2">
              <p className="text-xs font-medium text-muted-foreground">What the law says</p>
              {refs.map((r) => (
                <LawQuote key={r.article_id} reference={r} article={articles.get(r.article_id)} onOpen={onOpenLawArticle} />
              ))}
            </div>
          )}

          {(main.business_consequence || others.length > 0) && (
            <div className="flex flex-col gap-3 pt-3 border-t">
              {main.business_consequence && (
                <div className="flex flex-col gap-1">
                  <p className="text-xs font-medium text-muted-foreground">What it risks</p>
                  <ReadMore text={main.business_consequence} lines={2} />
                </div>
              )}
              {others.length > 0 && (
                <div className="flex flex-col gap-1">
                  <p className="text-xs font-medium text-muted-foreground">Also found in this clause</p>
                  <ul className="flex flex-col gap-1">
                    {others.map((f) => (
                      <li key={f.finding_id} className="flex items-start gap-2 text-sm" dir="auto">
                        <span
                          className={cn(
                            "mt-1.5 size-1.5 rounded-full shrink-0",
                            f.severity === "critical" ? "bg-red-500" : f.severity === "high" ? "bg-orange-500" : "bg-yellow-500"
                          )}
                          aria-hidden
                        />
                        <span>
                          {f.title} <span className="text-xs text-muted-foreground">({SEVERITY_LABEL[f.severity]?.toLowerCase()})</span>
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}

/** A long explanation, three lines until the reader asks for the rest. */
function ReadMore({ text, lines = 3 }: { text: string; lines?: 2 | 3 }) {
  const [open, setOpen] = useState(false);
  const long = text.length > (lines === 2 ? 160 : 240);
  return (
    <div className="text-sm text-foreground/85 text-pretty" dir="auto">
      <p className={cn(!open && long && (lines === 2 ? "line-clamp-2" : "line-clamp-3"))}>{text}</p>
      {long && (
        <button type="button" onClick={() => setOpen(!open)} className="text-xs font-medium text-orange-700 hover:underline mt-0.5">
          {open ? "Show less" : "Read more"}
        </button>
      )}
    </div>
  );
}

function LawQuote({
  reference,
  article,
  onOpen,
}: {
  reference: LawReference;
  article?: LawSliceArticle;
  onOpen: (articleId: string) => void;
}) {
  const num = article ? articleNumber(article) : reference.article_id.replace(/^.*-art-/, "");
  const lawName = article?.law_label ?? lawIdLabel(reference.article_id.replace(/-art-.*$/, ""));
  const title = `Article ${num} — ${lawName}`;
  return (
    <div className="rounded-lg border bg-muted/20 p-3 flex flex-col gap-1.5">
      <div className="flex items-center gap-2 flex-wrap">
        <GavelIcon className="size-4 text-orange-700 shrink-0" aria-hidden />
        <button
          type="button"
          onClick={() => onOpen(reference.article_id)}
          className="text-sm font-semibold hover:underline text-start"
        >
          {title}
        </button>
        <span className="ms-auto">
          <ViewJoPageButton url={article?.source_url_fr} quote={reference.quote} title={title} />
        </span>
      </div>
      {reference.quote && (
        <blockquote {...langProps(reference.quote)} className="font-serif text-sm leading-6 text-foreground/90 border-s-2 border-primary/50 ps-3 text-pretty">
          « {reference.quote} »
        </blockquote>
      )}
    </div>
  );
}

// ─── The fix ────────────────────────────────────────────────────────────────

type Draft = { text: string; origin: "law" | "ai" | "edited"; rationale?: string };

function ClauseFix({
  contract,
  group,
  canEdit,
  steps,
}: {
  contract: ContractDocument;
  group: Group;
  canEdit: boolean;
  steps: string[];
}) {
  const clause = group.clause!;
  const clauseId = String(clause.clause_id);
  const current = clause.text || clause.content || "";
  const fromLaw = proposalOf(group);

  const [draft, setDraft] = useState<Draft | null>(fromLaw ? { text: fromLaw, origin: "law" } : null);
  const [editing, setEditing] = useState(false);
  const [editText, setEditText] = useState("");
  const [mode, setMode] = useState<"changes" | "new" | null>(null);

  const queryClient = useQueryClient();
  const { disabled: aiDisabled, reason: aiReason } = useAiActionsDisabled();
  const regenerate = useRegenerateClause();
  const save = useUpdateClause();
  const fromTemplate = contract.source === "drafted" && !!contract.template;

  const draftWithAi = () =>
    regenerate.mutate(
      { contractId: contract._id, clauseId },
      { onSuccess: (r) => setDraft({ text: r.text, origin: "ai", rationale: r.rationale }) }
    );

  const apply = (text: string) =>
    save.mutate(
      { contractId: contract._id, clauseId, data: { text, expected_version: contract.version } },
      {
        onSuccess: (updated) => {
          toast.success(`Fix applied. The contract is now v${updated.version}.`);
          setEditing(false);
          invalidateContract(queryClient, contract._id);
        },
        onError: (e) => {
          if (getVersionConflict(e)) {
            toast.error("Someone else changed this contract. The latest version is loaded; apply the fix again.");
            invalidateContract(queryClient, contract._id);
          }
        },
      }
    );

  const noEdit = !canEdit ? "Requires Editor role or higher" : undefined;

  if (editing) {
    return (
      <div className="flex flex-col gap-2">
        <p className="text-xs font-medium text-muted-foreground">Your wording</p>
        <Textarea
          value={editText}
          onChange={(e) => setEditText(e.target.value)}
          rows={Math.min(16, Math.max(6, editText.split("\n").length + 2))}
          className="font-serif text-sm leading-6 rounded-xl"
          dir="auto"
          aria-label="Clause text"
        />
        <div className="flex items-center gap-2 justify-end">
          <Button variant="ghost" size="sm" onClick={() => setEditing(false)} disabled={save.isPending}>
            Cancel
          </Button>
          <Button size="sm" onClick={() => apply(editText)} disabled={save.isPending || !editText.trim() || !!noEdit} title={noEdit}>
            {save.isPending ? <CircleNotchIcon className="size-4 animate-spin" /> : <CheckCircleIcon className="size-4" />}
            Apply this wording
          </Button>
        </div>
      </div>
    );
  }

  if (!draft) {
    return (
      <div className="flex flex-col gap-3 p-3 rounded-lg border bg-muted/20">
        {steps.length > 0 && (
          <div className="flex flex-col gap-1.5">
            <p className="text-xs font-medium text-muted-foreground">How to fix it</p>
            <ol className="flex flex-col gap-1.5 list-decimal ps-5 text-sm text-pretty">
              {steps.map((s) => (
                <li key={s} dir="auto">
                  {s}
                </li>
              ))}
            </ol>
          </div>
        )}
        <div className="flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            onClick={draftWithAi}
            disabled={regenerate.isPending || !!noEdit || (aiDisabled && !fromTemplate)}
            title={noEdit ?? (aiDisabled && !fromTemplate ? aiReason : undefined)}
          >
            {regenerate.isPending ? <CircleNotchIcon className="size-4 animate-spin" /> : <SparkleIcon className="size-4" />}
            {regenerate.isPending ? "Writing the new clause…" : "Write the fix"}
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              setEditText(current);
              setEditing(true);
            }}
            disabled={!!noEdit}
            title={noEdit}
          >
            <NotePencilIcon className="size-4" />
            Rewrite it myself
          </Button>
        </div>
      </div>
    );
  }

  // Compare the clause bodies; the title line is shown on its own.
  const before = presentClause(clause, group.next);
  const after = presentClause({ ...clause, text: draft.text }, group.next);
  const { parts, kept } = readableRedline(before.body, after.body);
  const titleChanged = after.title && after.title !== before.title;
  // A clause rewritten almost entirely reads better as the new text.
  const shownMode = mode ?? (kept < 0.35 ? "new" : "changes");
  return (
    <div className="flex flex-col gap-3 rounded-lg border border-primary/30 bg-primary/5 p-3">
      <div className="flex flex-wrap items-center gap-2">
        <p className="text-xs font-medium flex items-center gap-1.5">
          {draft.origin === "law" ? (
            <>
              <ScalesIcon className="size-4" />
              Proposed by the legal review, from the articles above
            </>
          ) : (
            <>
              <SparkleIcon className="size-4" />
              Written by the AI for this clause's findings
            </>
          )}
        </p>
        <div className="ms-auto flex items-center gap-0.5 p-0.5 rounded-full bg-card border text-xs" role="tablist" aria-label="Show">
          {(
            [
              ["changes", "Changes"],
              ["new", "New text"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              role="tab"
              aria-selected={shownMode === id}
              onClick={() => setMode(id)}
              className={cn(
                "px-2.5 py-1 rounded-full font-medium",
                shownMode === id ? "bg-foreground text-background" : "text-muted-foreground hover:text-foreground"
              )}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="rounded-lg bg-card border p-3 max-h-80 overflow-y-auto">
        {after.title && (
          <p className="font-serif text-sm font-semibold mb-2" dir="auto">
            {titleChanged && before.title && <del className="bg-red-500/10 text-red-700 me-1">{before.title}</del>}
            {titleChanged ? <ins className="bg-green-500/10 text-green-700 no-underline">{after.title}</ins> : after.title}
          </p>
        )}
        {shownMode === "changes" ? (
          <p className="font-serif text-sm leading-6 whitespace-pre-line text-pretty" dir="auto">
            {parts.map((p, i) =>
              p.kind === "same" ? (
                <span key={i}>{p.text}</span>
              ) : p.kind === "removed" ? (
                <del key={i} className="bg-red-500/10 text-red-700 decoration-red-700/60">
                  {p.text}
                </del>
              ) : (
                <ins key={i} className="bg-green-500/10 text-green-700 no-underline">
                  {p.text}
                </ins>
              )
            )}
          </p>
        ) : (
          <p className="font-serif text-sm leading-6 whitespace-pre-line text-pretty" dir="auto">
            {after.body}
          </p>
        )}
      </div>
      {draft.rationale && <p className="text-xs text-muted-foreground text-pretty">{draft.rationale}</p>}

      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" onClick={() => apply(draft.text)} disabled={save.isPending || !!noEdit} title={noEdit}>
          {save.isPending ? <CircleNotchIcon className="size-4 animate-spin" /> : <CheckCircleIcon className="size-4" />}
          Apply this fix
        </Button>
        <Button
          variant="outline"
          size="sm"
          onClick={() => {
            setEditText(draft.text);
            setEditing(true);
          }}
          disabled={save.isPending || !!noEdit}
          title={noEdit}
        >
          <NotePencilIcon className="size-4" />
          Edit first
        </Button>
        <Button
          variant="ghost"
          size="sm"
          onClick={draftWithAi}
          disabled={regenerate.isPending || save.isPending || !!noEdit || (aiDisabled && !fromTemplate)}
          title={noEdit ?? (aiDisabled && !fromTemplate ? aiReason : undefined)}
        >
          {regenerate.isPending ? <CircleNotchIcon className="size-4 animate-spin" /> : <ArrowsClockwiseIcon className="size-4" />}
          {regenerate.isPending ? "Writing…" : "Try another wording"}
        </Button>
        {draft.origin !== "law" && (
          <Button
            variant="ghost"
            size="sm"
            className="ms-auto"
            onClick={() => setDraft(fromLaw ? { text: fromLaw, origin: "law" } : null)}
            disabled={save.isPending}
          >
            <XIcon className="size-4" />
            Discard
          </Button>
        )}
      </div>
      <p className="text-[11px] text-muted-foreground flex items-center gap-1">
        <WarningCircleIcon className="size-3.5" />
        Applying saves the clause as v{contract.version + 1}. Nothing changes until you apply.
      </p>
    </div>
  );
}

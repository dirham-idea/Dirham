import {
  ContractStatus,
  Severity,
  type ComplianceFinding,
  type ContractDocument,
} from "@/actions/contracts";

// Everything the dashboard shows, derived from the contracts the user can
// see. Pure and synchronous: no estimates, no fillers. A figure the data
// can't back (e.g. a check with no finish time) is left out, not guessed.

export type ActivityMetricKey = "added" | "checked" | "findings";
export const ACTIVITY_PERIODS = [7, 30, 90] as const;
export type ActivityPeriod = (typeof ACTIVITY_PERIODS)[number];

export interface ActivityDay {
  /** Local calendar day, yyyy-mm-dd. */
  day: string;
  added: number;
  checked: number;
  findings: number;
}

export type AttentionReason = "check_failed" | "serious_findings" | "not_checked";

export interface AttentionItem {
  contract: ContractDocument;
  reason: AttentionReason;
  /** Critical + high findings, for the serious_findings reason. */
  serious: number;
}

export interface SeverityCounts {
  critical: number;
  high: number;
  medium: number;
  low: number;
  info: number;
}

/** Where each contract stands. The four buckets add up to the total, and
 * each matches one filter of the contracts list (step + treatment). */
export interface Pipeline {
  notChecked: number;
  readyForReview: number;
  closed: number;
  rejected: number;
}

export interface ContractAnalytics {
  /** The contracts these figures came from, for panels that list them. */
  contracts: ContractDocument[];
  total: number;
  pipeline: Pipeline;
  open: number;
  closed: number;
  rejected: number;
  untreated: number;
  /** One entry per day for the last 90 days, oldest first. */
  days: ActivityDay[];
  /** Findings of the last completed check of each contract. */
  severity: SeverityCounts;
  checkedContracts: number;
  domains: { domain: string; count: number }[];
  attention: AttentionItem[];
}

const OPEN = new Set<ContractStatus>([ContractStatus.DRAFT, ContractStatus.UNDER_REVIEW]);

function dayKey(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function findingsOf(c: ContractDocument): ComplianceFinding[] {
  return c.risks ?? c.findings ?? [];
}

function isChecked(c: ContractDocument): boolean {
  const s = c.compliance?.status;
  return s === "done" || s === "stale";
}

export function analyzeContracts(contracts: ContractDocument[], now = new Date()): ContractAnalytics {
  const days: ActivityDay[] = [];
  const index = new Map<string, ActivityDay>();
  for (let i = 89; i >= 0; i--) {
    const d = new Date(now);
    d.setHours(0, 0, 0, 0);
    d.setDate(d.getDate() - i);
    const entry = { day: dayKey(d), added: 0, checked: 0, findings: 0 };
    days.push(entry);
    index.set(entry.day, entry);
  }

  const severity: SeverityCounts = { critical: 0, high: 0, medium: 0, low: 0, info: 0 };
  const domains = new Map<string, number>();
  const attention: AttentionItem[] = [];
  let checkedContracts = 0;

  for (const c of contracts) {
    const added = index.get(dayKey(new Date(c.created_at)));
    if (added) added.added += 1;

    const findings = findingsOf(c);
    const open = OPEN.has(c.status);

    if (isChecked(c)) {
      checkedContracts += 1;
      // The stage's updated_at is when the check last finished.
      const finished = c.compliance?.updated_at ? index.get(dayKey(new Date(c.compliance.updated_at))) : undefined;
      if (finished) {
        finished.checked += 1;
        finished.findings += findings.length;
      }
      for (const f of findings) {
        if (f.severity in severity) severity[f.severity as keyof SeverityCounts] += 1;
        if (f.domain) domains.set(f.domain, (domains.get(f.domain) ?? 0) + 1);
      }
    }

    if (!open) continue;
    const serious = findings.filter(
      (f) => f.severity === Severity.CRITICAL || f.severity === Severity.HIGH,
    ).length;
    if (c.compliance?.status === "failed" || c.extraction?.status === "failed") {
      attention.push({ contract: c, reason: "check_failed", serious });
    } else if (isChecked(c) && serious > 0) {
      attention.push({ contract: c, reason: "serious_findings", serious });
    } else if (!isChecked(c) && c.compliance?.status !== "running" && !c.active_job) {
      attention.push({ contract: c, reason: "not_checked", serious });
    }
  }

  const rank: Record<AttentionReason, number> = { check_failed: 0, serious_findings: 1, not_checked: 2 };
  attention.sort(
    (a, b) =>
      rank[a.reason] - rank[b.reason] ||
      b.serious - a.serious ||
      +new Date(b.contract.last_updated ?? b.contract.created_at) -
        +new Date(a.contract.last_updated ?? a.contract.created_at),
  );

  // Same rule as lib/contract-status isTreated (not imported: it would cycle
  // through actions/contracts).
  const treated = (c: ContractDocument) => c.extraction?.status === "done" && c.compliance?.status === "done";
  const pipeline: Pipeline = {
    notChecked: contracts.filter((c) => OPEN.has(c.status) && !treated(c)).length,
    readyForReview: contracts.filter((c) => OPEN.has(c.status) && treated(c)).length,
    closed: contracts.filter((c) => c.status === ContractStatus.APPROVED || c.status === ContractStatus.SIGNED)
      .length,
    rejected: contracts.filter((c) => c.status === ContractStatus.REJECTED).length,
  };

  return {
    contracts,
    total: contracts.length,
    pipeline,
    open: contracts.filter((c) => OPEN.has(c.status)).length,
    closed: contracts.filter((c) => c.status === ContractStatus.APPROVED || c.status === ContractStatus.SIGNED)
      .length,
    rejected: contracts.filter((c) => c.status === ContractStatus.REJECTED).length,
    // FR-PIPE-08: pipeline state, same rule as getDashboardStats.
    untreated: contracts.filter((c) => !(c.extraction?.status === "done" && c.compliance?.status === "done"))
      .length,
    days,
    severity,
    checkedContracts,
    domains: [...domains.entries()]
      .map(([domain, count]) => ({ domain, count }))
      .sort((a, b) => b.count - a.count),
    attention,
  };
}

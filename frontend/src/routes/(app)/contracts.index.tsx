import { useHeader } from "@/stores/header";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useMemo, useState } from "react";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { CircleNotchIcon, MagnifyingGlassIcon, UploadSimpleIcon } from "@phosphor-icons/react";
import { formatDistanceToNowStrict, format, differenceInDays } from "date-fns";
import { useContractAnalytics, useInfiniteContracts } from "@/actions/hooks/use-contracts";
import { ContractStatus, type ContractDocument } from "@/actions/contracts";
import { humanize } from "@/lib/format";
import { isTreated } from "@/lib/contract-status";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

type ProcessingStep = "all" | "pending" | "completed" | "discarded";
type TreatmentFilter = "all" | "treated" | "untreated";
type ContractsSearch = { step?: ProcessingStep; treatment?: TreatmentFilter };

const STEPS: ProcessingStep[] = ["all", "pending", "completed", "discarded"];
const TREATMENTS: TreatmentFilter[] = ["all", "treated", "untreated"];

export const Route = createFileRoute("/(app)/contracts/" as any)({
  // ?step=…&treatment=… so the dashboard's figures open the matching tab
  validateSearch: (search: Record<string, unknown>): ContractsSearch => ({
    step: STEPS.includes(search.step as ProcessingStep) ? (search.step as ProcessingStep) : undefined,
    treatment: TREATMENTS.includes(search.treatment as TreatmentFilter)
      ? (search.treatment as TreatmentFilter)
      : undefined,
  }),
  component: RouteComponent,
});

// The same four stages as the dashboard's register, each one a step/treatment
// pair, so a link from there lands on the matching tab.
type TabKey = "all" | "notChecked" | "readyForReview" | "closed" | "rejected";
const TABS: { key: TabKey; label: string; search: ContractsSearch }[] = [
  { key: "all", label: "All", search: {} },
  { key: "notChecked", label: "Not checked", search: { step: "pending", treatment: "untreated" } },
  { key: "readyForReview", label: "Ready for review", search: { step: "pending", treatment: "treated" } },
  { key: "closed", label: "Approved or signed", search: { step: "completed" } },
  { key: "rejected", label: "Rejected", search: { step: "discarded" } },
];

function stepOf(c: ContractDocument): ProcessingStep {
  if (c.status === ContractStatus.APPROVED || c.status === ContractStatus.SIGNED) return "completed";
  if (c.status === ContractStatus.REJECTED) return "discarded";
  if (c.status === ContractStatus.DRAFT || c.status === ContractStatus.UNDER_REVIEW) return "pending";
  return "all";
}

function stageLabel(c: ContractDocument): string {
  const step = stepOf(c);
  if (step === "completed") return c.status === ContractStatus.SIGNED ? "Signed" : "Approved";
  if (step === "discarded") return "Rejected";
  if (c.compliance?.status === "failed" || c.extraction?.status === "failed") return "Check failed";
  if (c.status === ContractStatus.PROCESSING_FAILED) return "Processing stopped";
  return isTreated(c) ? "Ready for review" : "Not checked";
}

const LEVELS = ["critical", "high", "medium", "low", "info"] as const;
type Level = (typeof LEVELS)[number];
const LEVEL_BAR: Record<Level, string> = {
  critical: "bg-sev-critical",
  high: "bg-sev-high",
  medium: "bg-sev-medium",
  low: "bg-sev-low",
  info: "bg-sev-info",
};

function severityCounts(c: ContractDocument): Record<Level, number> {
  const counts = { critical: 0, high: 0, medium: 0, low: 0, info: 0 };
  for (const r of c.risks || []) {
    const s = r.severity?.toLowerCase() as Level;
    if (s in counts) counts[s] += 1;
  }
  return counts;
}

function worstLevel(c: ContractDocument): Level | null {
  const counts = severityCounts(c);
  return LEVELS.find((l) => counts[l] > 0) ?? null;
}

// A bar of the findings by level, with the worst level in words, so the
// cell reads without colour.
function FindingsCell({ contract }: { contract: ContractDocument }) {
  if (!isTreated(contract)) {
    const failed = contract.compliance?.status === "failed" || contract.extraction?.status === "failed";
    return (
      <Link
        to="/contracts/$id"
        params={{ id: contract._id }}
        onClick={(e) => e.stopPropagation()}
        className="text-sm font-medium text-rust underline-offset-4 hover:underline"
      >
        {failed ? "Open to retry the check" : "Open to run the check"}
      </Link>
    );
  }
  const counts = severityCounts(contract);
  const total = LEVELS.reduce((n, l) => n + counts[l], 0);
  if (total === 0) return <span className="text-sm text-zinc-600">No findings</span>;
  const worst = LEVELS.find((l) => counts[l] > 0)!;
  const rest = total - counts[worst];
  const serious = worst === "critical" || worst === "high";
  return (
    <div className="w-40">
      <div className="flex h-1.5 gap-0.5 overflow-hidden rounded-full" aria-hidden="true">
        {LEVELS.filter((l) => counts[l] > 0).map((l) => (
          <span key={l} className={LEVEL_BAR[l]} style={{ flexGrow: counts[l] }} />
        ))}
      </div>
      <p className={cn("mt-1 text-xs tabular-nums", serious ? "font-medium text-rust" : "text-zinc-600")}>
        {counts[worst]} {worst}
        {rest > 0 && `, ${rest} more`}
      </p>
    </div>
  );
}

function updatedLabel(iso: string) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return differenceInDays(new Date(), d) < 7
    ? formatDistanceToNowStrict(d, { addSuffix: true })
    : format(d, "d MMM yyyy");
}

function RouteComponent() {
  useHeader("Contracts");
  const search = Route.useSearch() as ContractsSearch;
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("all");
  const [worst, setWorst] = useState<"any" | "serious" | "none">("any");

  const { data, isLoading, error, fetchNextPage, hasNextPage, isFetchingNextPage } =
    useInfiniteContracts();
  // Counts come from the whole list, not just the pages loaded so far.
  const { data: analytics } = useContractAnalytics();

  const contracts = useMemo(() => data?.pages.flat() || [], [data]);
  const step = search.step ?? "all";
  const treatment = search.treatment ?? "all";
  const activeTab =
    TABS.find((t) => (t.search.step ?? "all") === step && (t.search.treatment ?? "all") === treatment)?.key ??
    "all";

  const counts: Partial<Record<TabKey, number>> = analytics
    ? {
        all: analytics.total,
        notChecked: analytics.pipeline.notChecked,
        readyForReview: analytics.pipeline.readyForReview,
        closed: analytics.pipeline.closed,
        rejected: analytics.pipeline.rejected,
      }
    : {};

  const categories = useMemo(
    () => [...new Set(contracts.map((c) => c.category).filter(Boolean) as string[])].sort(),
    [contracts],
  );

  const rows = contracts
    .filter((c) => {
      if (query && !c.file_name.toLowerCase().includes(query.toLowerCase())) return false;
      if (step !== "all" && stepOf(c) !== step) return false;
      if (treatment === "treated" && !isTreated(c)) return false;
      if (treatment === "untreated" && isTreated(c)) return false;
      if (category !== "all" && c.category !== category) return false;
      const w = worstLevel(c);
      if (worst === "serious" && !(w === "critical" || w === "high")) return false;
      if (worst === "none" && (!isTreated(c) || w !== null)) return false;
      return true;
    })
    .sort(
      (a, b) =>
        new Date(b.last_updated || b.created_at).getTime() - new Date(a.last_updated || a.created_at).getTime(),
    );

  const waiting = analytics?.pipeline.readyForReview;

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="text-sm text-zinc-600 tabular-nums">
            {analytics
              ? `${analytics.total} contract${analytics.total === 1 ? "" : "s"}${
                  waiting ? `, ${waiting} ready for your review` : ""
                }`
              : "Loading…"}
          </p>
        </div>
        <Button asChild className="text-zinc-950">
          <Link to="/contracts/create/upload">
            <UploadSimpleIcon className="size-4" />
            Import a contract
          </Link>
        </Button>
      </header>

      <section className="overflow-hidden rounded-xl border bg-card shadow-island">
        <nav aria-label="Stage" className="flex flex-wrap gap-1 border-b px-3 pt-1">
          {TABS.map((t) => {
            const selected = t.key === activeTab;
            return (
              <Link
                key={t.key}
                to="/contracts"
                search={t.search as never}
                aria-current={selected ? "page" : undefined}
                className={cn(
                  "-mb-px border-b-2 px-3 py-3 text-sm transition-colors focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-ring",
                  selected
                    ? "border-ink font-semibold text-foreground"
                    : "border-transparent text-zinc-600 hover:text-foreground",
                )}
              >
                {t.label}
                {counts[t.key] !== undefined && <span className="ms-1.5 tabular-nums text-zinc-600">{counts[t.key]}</span>}
              </Link>
            );
          })}
        </nav>

        <div className="flex flex-wrap items-center gap-3 p-4">
          <div className="relative min-w-60 flex-1">
            <MagnifyingGlassIcon
              className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-zinc-600"
              aria-hidden="true"
            />
            <Input
              placeholder="Search by file name"
              aria-label="Search by file name"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="pl-9"
            />
          </div>
          <Select value={category} onValueChange={setCategory}>
            <SelectTrigger className="w-full sm:w-44" aria-label="Contract type">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">Any type</SelectItem>
              {categories.map((c) => (
                <SelectItem key={c} value={c}>
                  {humanize(c)}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Select value={worst} onValueChange={(v) => setWorst(v as typeof worst)}>
            <SelectTrigger className="w-full sm:w-52" aria-label="Findings">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="any">Any findings</SelectItem>
              <SelectItem value="serious">Critical or high</SelectItem>
              <SelectItem value="none">Checked, no findings</SelectItem>
            </SelectContent>
          </Select>
        </div>

        {isLoading && (
          <div className="flex items-center justify-center py-16">
            <CircleNotchIcon className="size-6 animate-spin text-zinc-600" aria-label="Loading contracts" />
          </div>
        )}

        {error && (
          <p role="alert" className="px-4 py-16 text-center text-sm text-rust">
            The contracts could not be loaded. Reload the page to try again.
          </p>
        )}

        {!isLoading && !error && rows.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-t text-left text-xs text-zinc-600">
                  <th scope="col" className="px-4 py-2.5 font-medium">Contract</th>
                  <th scope="col" className="hidden px-2 py-2.5 font-medium md:table-cell">Stage</th>
                  <th scope="col" className="hidden px-2 py-2.5 font-medium sm:table-cell">Findings</th>
                  <th scope="col" className="px-4 py-2.5 text-right font-medium">Updated</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((c) => {
                  const stage = stageLabel(c);
                  return (
                    <tr
                      key={c._id}
                      onClick={() => navigate({ to: "/contracts/$id", params: { id: c._id } })}
                      className="cursor-pointer border-t transition-colors hover:bg-muted/50"
                    >
                      <td className="px-4 py-3.5">
                        <Link
                          to="/contracts/$id"
                          params={{ id: c._id }}
                          onClick={(e) => e.stopPropagation()}
                          className="font-medium text-foreground underline-offset-4 hover:underline"
                        >
                          {c.file_name}
                        </Link>
                        <p className="mt-0.5 text-xs text-zinc-600">
                          {[humanize(c.category), `version ${c.version}`].filter(Boolean).join(", ")}
                        </p>
                        {/* Narrow screens drop the stage column, so it moves under the name */}
                        <p className={cn("mt-1 text-xs md:hidden", stage === "Check failed" ? "font-medium text-rust" : "text-zinc-600")}>
                          {stage}
                        </p>
                      </td>
                      <td className="hidden px-2 py-3.5 md:table-cell">
                        <span className={cn(stage === "Check failed" && "font-medium text-rust")}>{stage}</span>
                      </td>
                      <td className="hidden px-2 py-3.5 sm:table-cell">
                        <FindingsCell contract={c} />
                      </td>
                      <td className="whitespace-nowrap px-4 py-3.5 text-right tabular-nums text-zinc-600">
                        {updatedLabel(c.last_updated || c.created_at)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {!isLoading && !error && rows.length === 0 && (
          <div className="border-t px-4 py-16 text-center">
            <p className="font-medium">No contracts here</p>
            <p className="mt-1 text-sm text-zinc-600">
              {contracts.length === 0
                ? "Import your first contract to check it against your policies and Algerian law."
                : "Try another tab, or clear the search and filters."}
            </p>
          </div>
        )}
      </section>

      {hasNextPage && (
        <div className="flex justify-center">
          <Button onClick={() => fetchNextPage()} disabled={isFetchingNextPage} variant="outline">
            {isFetchingNextPage && <CircleNotchIcon className="size-4 animate-spin" />}
            {isFetchingNextPage ? "Loading…" : "Load more"}
          </Button>
        </div>
      )}
    </div>
  );
}

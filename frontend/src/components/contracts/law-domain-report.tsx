import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowsClockwiseIcon,
  CircleNotchIcon,
  GitForkIcon,
  InfoIcon,
  PencilSimpleLineIcon,
  ScalesIcon,
  SealCheckIcon,
  WarningCircleIcon,
  WarningIcon,
} from "@phosphor-icons/react";
import { api } from "@/actions/api";
import type {
  ComplianceFinding,
  ContractDocument,
  DomainCoverage,
  LawConflict,
  LawDomainResult,
  LawDomainRun,
  LawReference,
  LawSliceArticle,
  RoutedDomain,
} from "@/actions/contracts";
import { useRetryLawDomain, useRetryLawSummary } from "@/actions/hooks/use-contracts";
import { useAiActionsDisabled } from "@/actions/hooks/use-health";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { articleNumber, lawIdLabel } from "@/components/contracts/law-citation";
import { cn } from "@/lib/utils";

// The law report per field of law (FR-FIELD-02/05/06/07, #53): one card per
// domain with its coverage, the findings grouped by domain then verdict, the
// risks only a rule across domains finds, how each clause was routed, and the
// summary. Everything here is read from the stored report; nothing is
// inferred in the browser (NFR-01).

interface LawDomainInfo {
  slug: string;
  name: string;
  is_base: boolean;
}

const COVERAGE: Record<DomainCoverage, { label: string; className: string }> = {
  covered: { label: "Covered", className: "bg-green-500/10 text-green-700" },
  partial: { label: "Partial", className: "bg-amber-500/10 text-amber-700" },
  not_covered: { label: "Not covered", className: "bg-muted text-foreground" },
  failed: { label: "Failed", className: "bg-red-500/10 text-red-700" },
  stale: { label: "Out of date", className: "bg-amber-500/10 text-amber-700" },
};

const VERDICT_LABEL: Record<string, string> = {
  void: "Void under the law",
  reducible_by_judge: "Reducible by a judge",
  missing_mandatory: "Missing a required element",
  deviation_allowed: "Deviation the law allows",
  other: "Other findings",
};
const VERDICT_ORDER = ["void", "missing_mandatory", "reducible_by_judge", "deviation_allowed", "other"];

const SEVERITY_TEXT: Record<string, string> = {
  critical: "bg-red-500/10 text-red-700",
  high: "bg-orange-500/10 text-orange-700",
  medium: "bg-amber-500/10 text-amber-700",
  low: "bg-blue-500/10 text-blue-700",
};

const ROUTE_REASON: Record<RoutedDomain["reason"], string> = {
  base: "every clause goes to general contract law",
  reference: "the clause cites this domain's law",
  keyword: "the clause uses this domain's terms",
  category: "the contract's type belongs to this domain",
  llm: "the classifier chose it",
};

function useLawDomainNames() {
  const { data } = useQuery({
    queryKey: ["law", "domains"],
    queryFn: () => api.get<{ domains: LawDomainInfo[] }>("/law/domains"),
    staleTime: 5 * 60_000,
  });
  return useMemo(() => {
    const names = new Map((data?.domains ?? []).map((d) => [d.slug, d.name]));
    return (slug: string) => names.get(slug) ?? slug.charAt(0).toUpperCase() + slug.slice(1);
  }, [data]);
}

function verdictOf(f: ComplianceFinding) {
  return f.legal_verdict ?? "other";
}

interface LawDomainReportProps {
  contract: ContractDocument;
  articles: Map<string, LawSliceArticle>;
  canEdit: boolean;
  onRewriteClause?: (clauseId: string) => void;
  onNavigateToClause?: (clauseId: string) => void;
  onOpenArticle?: (articleId: string) => void;
}

export function LawDomainReport({
  contract,
  articles,
  canEdit,
  onRewriteClause,
  onNavigateToClause,
  onOpenArticle,
}: LawDomainReportProps) {
  const report = contract.law_report;
  const runs = contract.law_domains ?? {};
  const domainName = useLawDomainNames();
  const retryDomain = useRetryLawDomain(contract._id);
  const busy = !!contract.active_job;

  const domains = useMemo(() => {
    const slugs = Object.keys(report?.domains ?? runs);
    // Specialists first, the base domain (it reads every clause) last.
    return slugs.sort((a, b) => Number(a === "civil") - Number(b === "civil"));
  }, [report, runs]);

  if (!report) {
    return (
      <Island>
        <div className="flex flex-col items-center gap-2 py-8 text-center">
          <ScalesIcon className="size-10 text-muted-foreground" />
          <p className="text-sm font-medium">No law report for this check.</p>
          <p className="text-sm text-muted-foreground max-w-prose">
            Checks run before the analysis per field of law have no report. Run the compliance check again to get one.
          </p>
        </div>
      </Island>
    );
  }

  const crossRisks = report.cross_domain_risks ?? [];
  const findings = report.findings.filter((f) => !f.cross_domain);

  return (
    <div className="flex flex-col gap-4">
      <p className="flex items-start gap-2 rounded-lg bg-muted p-3 text-sm" role="note">
        <InfoIcon className="size-4 mt-0.5 shrink-0" aria-hidden />
        <span>Decision support for a qualified lawyer, who makes the decision. This is not legal advice.</span>
      </p>
      {report.stale && (
        <p className="flex items-start gap-2 rounded-lg bg-amber-500/10 p-3 text-sm text-amber-700">
          <WarningIcon className="size-4 mt-0.5 shrink-0" aria-hidden />
          The contract changed after this check. Run it again to update the law report.
        </p>
      )}

      <SummaryCard contract={contract} canEdit={canEdit} />

      <Island>
        <h3 className="flex items-center gap-2 font-semibold">
          <ScalesIcon className="size-5" aria-hidden /> By field of law
        </h3>
        <p className="mt-1 text-sm text-muted-foreground">
          Each field of law was checked by its own specialist, on the clauses routed to it.
        </p>
        <ul className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {domains.map((slug) => (
            <DomainCard
              key={slug}
              name={domainName(slug)}
              result={report.domains[slug]}
              run={runs[slug]}
              retry={
                runs[slug]?.status === "failed" || report.domains[slug]?.coverage === "failed"
                  ? {
                      onClick: () => retryDomain.mutate(slug),
                      pending: retryDomain.isPending && retryDomain.variables === slug,
                      reason: !canEdit
                        ? "Requires Editor role or higher"
                        : busy
                          ? "A job is already running for this contract"
                          : undefined,
                    }
                  : undefined
              }
            />
          ))}
        </ul>
      </Island>

      {crossRisks.length > 0 && (
        <section
          aria-labelledby="cross-risks"
          className="p-6 border border-primary/40 rounded-xl shadow-island bg-primary/5"
        >
          <h3 id="cross-risks" className="flex items-center gap-2 font-semibold">
            <GitForkIcon className="size-5" aria-hidden /> Risks across fields
          </h3>
          <p className="mt-1 text-sm text-muted-foreground">
            Found by a rule that weighs facts from several fields of law together, which no single specialist sees.
          </p>
          <ul className="mt-4 flex flex-col gap-3">
            {crossRisks.map((f) => (
              <li key={f.fingerprint ?? f.finding_id} className="rounded-lg border bg-card p-4">
                <FindingBody
                  finding={f}
                  articles={articles}
                  domainName={domainName}
                  onNavigateToClause={onNavigateToClause}
                  onOpenArticle={onOpenArticle}
                />
                {f.cross_domain && (
                  <div className="mt-3">
                    <p className="text-xs font-medium text-muted-foreground">
                      Why it fired: score {f.cross_domain.score} of {f.cross_domain.threshold} needed
                    </p>
                    <ul className="mt-1.5 flex flex-col gap-1 text-sm">
                      {f.cross_domain.indicators.map((ind, i) => (
                        <li key={`${ind.fact}-${i}`} className="flex items-start gap-2">
                          <span className="mt-0.5 shrink-0 rounded-full bg-muted px-2 text-xs tabular-nums">+{ind.weight}</span>
                          <span className="min-w-0">
                            <span className="font-medium">{ind.fact.replace(/^.*\./, "").replace(/_/g, " ")}</span>
                            {ind.source_quote && (
                              <span className="text-muted-foreground" dir="auto">
                                {" "}: « {ind.source_quote} »
                              </span>
                            )}
                            {ind.clause_id && (
                              <ClauseLink clauseId={ind.clause_id} onNavigateToClause={onNavigateToClause} />
                            )}
                          </span>
                        </li>
                      ))}
                    </ul>
                    {f.cross_domain.review_status !== "reviewed" && (
                      <p className="mt-2 text-xs text-amber-700">
                        This rule has not been reviewed by a lawyer yet.
                      </p>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      <Island>
        <h3 className="font-semibold">Findings by field of law</h3>
        {findings.length === 0 ? (
          <p className="mt-3 text-sm text-muted-foreground">
            No law finding in the fields that were covered. Fields that were not covered or failed say so above.
          </p>
        ) : (
          <div className="mt-3 flex flex-col gap-6">
            {domains
              .map((slug) => ({ slug, items: findings.filter((f) => (f.law_domains ?? [f.law_domain]).includes(slug)) }))
              .filter((g) => g.items.length > 0)
              .map(({ slug, items }) => (
                <section key={slug} aria-label={domainName(slug)}>
                  <h4 className="text-sm font-semibold">{domainName(slug)}</h4>
                  {VERDICT_ORDER.filter((v) => items.some((f) => verdictOf(f) === v)).map((v) => (
                    <div key={v} className="mt-3">
                      <p className="text-xs font-medium uppercase text-muted-foreground">{VERDICT_LABEL[v] ?? v}</p>
                      <ul className="mt-2 flex flex-col gap-2">
                        {items
                          .filter((f) => verdictOf(f) === v)
                          .map((f) => (
                            <li key={`${slug}-${f.fingerprint ?? f.finding_id}`} className="rounded-lg border p-4">
                              <FindingBody
                                finding={f}
                                articles={articles}
                                domainName={domainName}
                                conflict={report.conflicts.find((c) => f.affected_clauses?.some((a) => a.clause_id === c.clause_id))}
                                onNavigateToClause={onNavigateToClause}
                                onOpenArticle={onOpenArticle}
                              />
                              <FixAction finding={f} canEdit={canEdit} onRewriteClause={onRewriteClause} />
                            </li>
                          ))}
                      </ul>
                    </div>
                  ))}
                </section>
              ))}
          </div>
        )}
      </Island>

      <RoutingCard contract={contract} domainName={domainName} onNavigateToClause={onNavigateToClause} />
    </div>
  );
}

function DomainCard({
  name,
  result,
  run,
  retry,
}: {
  name: string;
  result?: LawDomainResult;
  run?: LawDomainRun;
  retry?: { onClick: () => void; pending: boolean; reason?: string };
}) {
  const coverage: DomainCoverage = result?.coverage ?? (run?.status === "failed" ? "failed" : "not_covered");
  const badge = COVERAGE[coverage];
  const reason = result?.coverage_reason ?? (coverage === "failed" ? run?.error : run?.skipped);
  return (
    <li className="rounded-lg border bg-muted/20 p-4">
      <div className="flex items-start justify-between gap-2">
        <p className="font-medium">{name}</p>
        <span className={cn("inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium", badge.className)}>
          {coverage === "covered" ? (
            <SealCheckIcon className="size-3.5" aria-hidden />
          ) : coverage === "failed" ? (
            <WarningCircleIcon className="size-3.5" aria-hidden />
          ) : (
            <InfoIcon className="size-3.5" aria-hidden />
          )}
          {badge.label}
        </span>
      </div>
      {reason && <p className="mt-1 text-xs text-muted-foreground text-pretty">{reason}</p>}
      {result && (
        <dl className="mt-3 grid grid-cols-3 gap-2 text-xs">
          <div>
            <dt className="text-muted-foreground">Clauses</dt>
            <dd className="text-sm font-semibold tabular-nums">{result.clauses}</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Articles</dt>
            <dd className="text-sm font-semibold tabular-nums">{result.articles}</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Findings</dt>
            <dd className="text-sm font-semibold tabular-nums">{result.findings}</dd>
          </div>
        </dl>
      )}
      {result && (Object.keys(result.by_verdict).length > 0 || Object.keys(result.by_severity).length > 0) && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {Object.entries(result.by_severity).map(([sev, n]) => (
            <span key={sev} className={cn("rounded-full px-2 py-0.5 text-xs font-medium", SEVERITY_TEXT[sev] ?? "bg-muted")}>
              {n} {sev}
            </span>
          ))}
          {Object.entries(result.by_verdict).map(([v, n]) => (
            <span key={v} className="rounded-full bg-muted px-2 py-0.5 text-xs">
              {n} {(VERDICT_LABEL[v] ?? v).toLowerCase()}
            </span>
          ))}
        </div>
      )}
      {result?.clean && <p className="mt-3 text-xs text-green-700">No finding in this field.</p>}
      {retry && (
        <span title={retry.reason} className="mt-3 inline-block">
          <Button size="sm" variant="outline" onClick={retry.onClick} disabled={!!retry.reason || retry.pending}>
            {retry.pending ? <CircleNotchIcon className="size-4 animate-spin" /> : <ArrowsClockwiseIcon className="size-4" />}
            Retry this field
          </Button>
        </span>
      )}
    </li>
  );
}

function FindingBody({
  finding,
  articles,
  domainName,
  conflict,
  onNavigateToClause,
  onOpenArticle,
}: {
  finding: ComplianceFinding;
  articles: Map<string, LawSliceArticle>;
  domainName: (slug: string) => string;
  conflict?: LawConflict;
  onNavigateToClause?: (clauseId: string) => void;
  onOpenArticle?: (articleId: string) => void;
}) {
  const domains = finding.law_domains?.length ? finding.law_domains : finding.law_domain ? [finding.law_domain] : [];
  return (
    <div>
      <div className="flex flex-wrap items-center gap-1.5">
        <span className={cn("rounded-full px-2 py-0.5 text-xs font-medium capitalize", SEVERITY_TEXT[finding.severity] ?? "bg-muted")}>
          {finding.severity}
        </span>
        {domains.map((d) => (
          <span key={d} className="rounded-full border px-2 py-0.5 text-xs">
            {domainName(d)}
          </span>
        ))}
        {finding.affected_clauses?.map((a) => (
          <ClauseLink key={a.clause_id} clauseId={a.clause_id} onNavigateToClause={onNavigateToClause} />
        ))}
      </div>
      <p className="mt-2 text-sm font-semibold" dir="auto">
        {finding.title}
      </p>
      <p className="mt-1 text-sm text-muted-foreground text-pretty" dir="auto">
        {finding.description}
      </p>
      {(finding.law_references ?? []).map((ref) => (
        <ArticleQuote key={ref.article_id} reference={ref} article={articles.get(ref.article_id)} onOpen={onOpenArticle} />
      ))}
      {conflict && (
        <p className="mt-2 flex items-start gap-2 rounded-lg bg-amber-500/10 p-2 text-xs text-amber-700">
          <WarningIcon className="size-3.5 mt-0.5 shrink-0" aria-hidden />
          <span>
            The fields disagreed on this clause ({conflict.verdicts.map((s) => `${s.domains.map(domainName).join(", ")}: ${(VERDICT_LABEL[s.verdict] ?? s.verdict).toLowerCase()}`).join("; ")}).{" "}
            {conflict.resolution.rule === "imperative_over_suppletive"
              ? "The mandatory article wins over the one parties may set aside."
              : "The more severe reading is kept."}
          </span>
        </p>
      )}
    </div>
  );
}

// French and Arabic side by side, as the official text gives them (FR-LAW-14).
function ArticleQuote({
  reference,
  article,
  onOpen,
}: {
  reference: LawReference;
  article?: LawSliceArticle;
  onOpen?: (articleId: string) => void;
}) {
  const num = article ? articleNumber(article) : reference.article_id.replace(/^.*-art-/, "");
  const law = article?.law_label ?? lawIdLabel(reference.article_id.replace(/-art-.*$/, ""));
  return (
    <div className="mt-2 rounded-lg bg-muted/40 p-3">
      <button
        type="button"
        onClick={() => onOpen?.(reference.article_id)}
        disabled={!onOpen}
        className="text-xs font-semibold hover:underline focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-orange-700/60 rounded"
      >
        Article {num} — {law}
      </button>
      <div className="mt-1 grid gap-3 md:grid-cols-2">
        {reference.quote && (
          <p className="text-sm text-pretty" dir="auto" lang="fr">
            « {reference.quote} »
          </p>
        )}
        {reference.quote_ar && (
          <p className="text-sm text-pretty" dir="rtl" lang="ar">
            « {reference.quote_ar} »
          </p>
        )}
      </div>
    </div>
  );
}

function FixAction({
  finding,
  canEdit,
  onRewriteClause,
}: {
  finding: ComplianceFinding;
  canEdit: boolean;
  onRewriteClause?: (clauseId: string) => void;
}) {
  const { disabled: aiDisabled, reason: aiReason } = useAiActionsDisabled();
  if (!finding.proposed_text) return null;
  const clauseId = finding.affected_clauses?.[0]?.clause_id;
  const reason = !canEdit
    ? "Requires Editor role or higher"
    : aiDisabled
      ? aiReason
      : !clauseId || !onRewriteClause
        ? "This finding isn't attached to a clause"
        : undefined;
  return (
    <div className="mt-3">
      <p className="text-xs font-medium text-muted-foreground">Proposed wording</p>
      <p className="mt-1 rounded-lg bg-muted/40 p-2 text-sm whitespace-pre-wrap text-pretty" dir="auto">
        {finding.proposed_text}
      </p>
      <div className="mt-2 flex flex-wrap items-center gap-3">
        <span title={reason}>
          <Button size="sm" variant="outline" disabled={!!reason} onClick={() => clauseId && onRewriteClause?.(clauseId)}>
            <PencilSimpleLineIcon className="size-4" />
            Apply fix
          </Button>
        </span>
        <span className="text-xs text-muted-foreground">You review the change before it is saved.</span>
      </div>
    </div>
  );
}

function SummaryCard({ contract, canEdit }: { contract: ContractDocument; canEdit: boolean }) {
  const report = contract.law_report!;
  const retry = useRetryLawSummary(contract._id);
  const { disabled: aiDisabled, reason: aiReason } = useAiActionsDisabled();
  if (report.summary) {
    return (
      <Island>
        <h3 className="font-semibold">Summary</h3>
        <p className="mt-2 text-sm text-pretty whitespace-pre-wrap" dir="auto">
          {report.summary}
        </p>
      </Island>
    );
  }
  if (!report.summary_error) return null;
  const reason = !canEdit
    ? "Requires Editor role or higher"
    : report.stale
      ? "Run a full check first: the report no longer matches the contract"
      : contract.active_job
        ? "A job is already running for this contract"
        : aiDisabled
          ? aiReason
          : undefined;
  return (
    <Island>
      <h3 className="font-semibold">Summary</h3>
      <p className="mt-2 flex items-start gap-2 text-sm text-red-700" role="alert">
        <WarningCircleIcon className="size-4 mt-0.5 shrink-0" aria-hidden />
        The summary couldn't be written: {report.summary_error}. The report below is complete without it.
      </p>
      <span title={reason} className="mt-3 inline-block">
        <Button size="sm" variant="outline" onClick={() => retry.mutate()} disabled={!!reason || retry.isPending}>
          {retry.isPending ? <CircleNotchIcon className="size-4 animate-spin" /> : <ArrowsClockwiseIcon className="size-4" />}
          Write the summary again
        </Button>
      </span>
    </Island>
  );
}

function RoutingCard({
  contract,
  domainName,
  onNavigateToClause,
}: {
  contract: ContractDocument;
  domainName: (slug: string) => string;
  onNavigateToClause?: (clauseId: string) => void;
}) {
  const plan = contract.routing_plan;
  if (!plan) return null;
  if (plan.status === "failed") {
    return (
      <Island>
        <h3 className="font-semibold">How clauses were routed</h3>
        <p className="mt-2 flex items-start gap-2 text-sm text-red-700" role="alert">
          <WarningCircleIcon className="size-4 mt-0.5 shrink-0" aria-hidden />
          Routing failed{plan.error ? `: ${plan.error}` : ""}. The fields of law could not be checked on their own clauses.
        </p>
      </Island>
    );
  }
  const clauses = contract.clauses ?? [];
  const unrouted = new Set(plan.unrouted_clauses ?? []);
  return (
    <Island>
      <h3 className="font-semibold">How clauses were routed</h3>
      <p className="mt-1 text-sm text-muted-foreground">
        Each clause went to the fields of law below. Point at a field to see why.
      </p>
      <ul className="mt-3 divide-y">
        {clauses.map((c) => {
          const id = String(c.clause_id);
          const routes = (plan.clauses?.[id] ?? []).filter((r) => r.domain !== "civil" || unrouted.has(id));
          return (
            <li key={id} className="flex flex-wrap items-center gap-2 py-2">
              <ClauseLink clauseId={id} label={c.heading ? `${id}. ${c.heading}` : `Clause ${id}`} onNavigateToClause={onNavigateToClause} />
              <span className="flex flex-wrap gap-1.5">
                {routes.map((r) => (
                  <Tooltip key={r.domain}>
                    <TooltipTrigger asChild>
                      <button
                        type="button"
                        className="rounded-full border px-2 py-0.5 text-xs focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-orange-700/60"
                      >
                        {domainName(r.domain)}
                      </button>
                    </TooltipTrigger>
                    <TooltipContent>
                      {`Sent because ${ROUTE_REASON[r.reason] ?? r.reason}, confidence ${Math.round(r.confidence * 100)}%`}
                    </TooltipContent>
                  </Tooltip>
                ))}
                {routes.length === 0 && <span className="text-xs text-muted-foreground">General contract law only</span>}
              </span>
            </li>
          );
        })}
      </ul>
      {unrouted.size > 0 && (
        <p className="mt-3 text-sm text-muted-foreground">
          {unrouted.size} clause{unrouted.size > 1 ? "s" : ""} matched no specialist field and {unrouted.size > 1 ? "were" : "was"} checked
          against general contract law only.
        </p>
      )}
    </Island>
  );
}

function ClauseLink({
  clauseId,
  label,
  onNavigateToClause,
}: {
  clauseId: string;
  label?: string;
  onNavigateToClause?: (clauseId: string) => void;
}) {
  const text = label ?? `Clause ${clauseId}`;
  if (!onNavigateToClause) return <span className="ms-1 text-xs text-muted-foreground">{text}</span>;
  return (
    <button
      type="button"
      onClick={() => onNavigateToClause(clauseId)}
      className="ms-1 text-xs font-medium text-orange-700 hover:underline focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-orange-700/60 rounded"
    >
      {text}
    </button>
  );
}

function Island({ children, className }: { children: React.ReactNode; className?: string }) {
  return <div className={cn("p-6 border rounded-xl shadow-island bg-card", className)}>{children}</div>;
}

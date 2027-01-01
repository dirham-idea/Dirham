import { countryName } from "@/lib/countries";
import {
  ArrowsClockwiseIcon,
  CircleNotchIcon,
  FileTextIcon,
  GavelIcon,
  InfoIcon,
  ScalesIcon,
  TreeStructureIcon,
  WarningIcon,
  XCircleIcon,
} from "@phosphor-icons/react";
import { useCallback, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { ContractDocument, LawSliceArticle, LawSliceFinding } from "@/actions/contracts";
import { useContractLaw } from "@/actions/hooks/use-contracts";
import { extractErrorMessage } from "@/actions/api";
import { Button } from "@/components/ui/button";
import {
  ForceChip,
  NatureChip,
  ReviewChip,
  SourceLinks,
  articleNumber,
  articleTitle,
  langProps,
  lawIdLabel,
  signedOn,
} from "@/components/contracts/law-citation";
import { cn } from "@/lib/utils";
import { LawDomainReport } from "@/components/contracts/law-domain-report";

interface ContractLawProps {
  contract: ContractDocument;
  selectedArticleId?: string;
  onSelectArticle: (articleId: string | undefined) => void;
  onNavigateToClause?: (clauseId: string) => void;
  // FR-FIELD-06: "Apply fix" opens the clause rewrite (diff → confirm, FR-AI-07).
  onRewriteClause?: (clauseId: string) => void;
  canEdit?: boolean;
}

type Link = { from: string; to: string; kind: "retrieved" | "cited" | "refers" | "amends" };

const SEVERITY_TEXT: Record<string, string> = {
  critical: "bg-red-500/10 text-red-700",
  high: "bg-orange-500/10 text-orange-700",
  medium: "bg-yellow-500/10 text-yellow-700",
  low: "bg-blue-500/10 text-blue-700",
};

function clauseKey(id: string) {
  return `clause:${id}`;
}

function articleKey(id: string) {
  return `article:${id}`;
}

/** The contract's Law tab (FR-LAW-08): the slice of the law graph the last
 * compliance check used — clauses → articles retrieved for them →
 * articles they refer to (or limits a rule cited) — with each article's
 * official text, references and findings. */
export function ContractLaw({
  contract,
  selectedArticleId,
  onSelectArticle,
  onNavigateToClause,
  onRewriteClause,
  canEdit = false,
}: ContractLawProps) {
  const { data, isLoading, isError, error, refetch, isFetching } = useContractLaw(contract._id);

  if (isLoading) return <LawSkeleton />;
  if (isError) {
    return (
      <Island>
        <div className="flex flex-col items-center gap-3 py-10 text-center" role="alert">
          <XCircleIcon className="size-10 text-destructive" />
          <p className="text-sm font-medium">Couldn't load the law used by this check.</p>
          <p className="text-sm text-muted-foreground max-w-prose">{extractErrorMessage(error)}</p>
          <Button variant="outline" size="sm" onClick={() => refetch()} disabled={isFetching}>
            {isFetching ? <CircleNotchIcon className="animate-spin" /> : <ArrowsClockwiseIcon />}
            Retry
          </Button>
        </div>
      </Island>
    );
  }
  if (!data?.checked || !data.law_check) {
    return (
      <Island>
        <EmptyState
          title="No compliance check has run on this contract yet."
          body="Run a compliance check to see the articles of law it compared each clause with."
        />
      </Island>
    );
  }
  return (
    <div className="flex flex-col gap-4">
      <LawDomainReport
        contract={contract}
        articles={new Map(data.articles.map((a) => [a.article_id, a]))}
        canEdit={canEdit}
        onRewriteClause={onRewriteClause}
        onNavigateToClause={onNavigateToClause}
        onOpenArticle={onSelectArticle}
      />
      <LawSlice
        contract={contract}
        articles={data.articles}
        edges={data.edges}
        findings={data.findings}
        lawCheck={data.law_check}
        selectedArticleId={selectedArticleId}
        onSelectArticle={onSelectArticle}
        onNavigateToClause={onNavigateToClause}
      />
    </div>
  );
}

function LawSlice({
  contract,
  articles,
  edges,
  findings,
  lawCheck,
  selectedArticleId,
  onSelectArticle,
  onNavigateToClause,
}: {
  contract: ContractDocument;
  articles: LawSliceArticle[];
  edges: { from: string; to: string; type: "REFERS_TO" | "AMENDED_BY" }[];
  findings: LawSliceFinding[];
  lawCheck: NonNullable<ContractDocument["law_check"]>;
  selectedArticleId?: string;
  onSelectArticle: (articleId: string | undefined) => void;
  onNavigateToClause?: (clauseId: string) => void;
}) {
  const byId = useMemo(() => new Map(articles.map((a) => [a.article_id, a])), [articles]);

  // Findings citing each article, and the clauses a cited-only article
  // (a rule limit) was cited for.
  const citingFindings = useMemo(() => {
    const m = new Map<string, LawSliceFinding[]>();
    for (const f of findings) for (const id of f.cites) m.set(id, [...(m.get(id) ?? []), f]);
    return m;
  }, [findings]);

  const links: Link[] = useMemo(() => {
    const out: Link[] = [];
    for (const a of articles) {
      if (a.role === "retrieved") {
        for (const c of a.clause_ids) out.push({ from: clauseKey(c), to: articleKey(a.article_id), kind: "retrieved" });
      } else if (a.role === "cited") {
        const clauses = new Set((citingFindings.get(a.article_id) ?? []).flatMap((f) => f.clause_ids));
        for (const c of clauses) out.push({ from: clauseKey(c), to: articleKey(a.article_id), kind: "cited" });
      }
    }
    for (const e of edges) {
      out.push({ from: articleKey(e.from), to: articleKey(e.to), kind: e.type === "AMENDED_BY" ? "amends" : "refers" });
    }
    return out;
  }, [articles, edges, citingFindings]);

  const clauseIds = useMemo(() => {
    const ids = new Set(links.filter((l) => l.from.startsWith("clause:")).map((l) => l.from.slice(7)));
    const order = (contract.clauses ?? []).map((c) => String(c.clause_id));
    return [...ids].sort((a, b) => order.indexOf(a) - order.indexOf(b));
  }, [links, contract.clauses]);
  const clauseHeading = useMemo(
    () => new Map((contract.clauses ?? []).map((c) => [String(c.clause_id), c.heading])),
    [contract.clauses],
  );

  // Lanes follow the contract: articles in the order of the first clause they
  // serve, references under the article citing them, so connectors don't cross.
  const { retrieved, others } = useMemo(() => {
    const rank = new Map(clauseIds.map((id, i) => [id, i]));
    const first = (a: LawSliceArticle, clauses: string[]) =>
      Math.min(...clauses.map((c) => rank.get(c) ?? 999), 999) * 1000 + (a.number ?? 0);
    const citedClauses = (a: LawSliceArticle) => (citingFindings.get(a.article_id) ?? []).flatMap((f) => f.clause_ids);
    const ret = articles
      .filter((a) => a.role === "retrieved")
      .sort((a, b) => first(a, a.clause_ids) - first(b, b.clause_ids));
    const pos = new Map(ret.map((a, i) => [a.article_id, i]));
    const parentPos = (a: LawSliceArticle) => {
      const parents = edges.filter((e) => e.to === a.article_id).map((e) => pos.get(e.from) ?? 999);
      return parents.length ? Math.min(...parents) : 999;
    };
    const oth = articles
      .filter((a) => a.role !== "retrieved")
      .sort((a, b) =>
        a.role === "cited" && b.role === "cited"
          ? first(a, citedClauses(a)) - first(b, citedClauses(b))
          : parentPos(a) - parentPos(b) || (a.number ?? 0) - (b.number ?? 0),
      );
    return { retrieved: ret, others: oth };
  }, [articles, edges, clauseIds, citingFindings]);

  const selected = selectedArticleId ? byId.get(selectedArticleId) : undefined;
  // Everything one hop from the selected article stays lit.
  const lit = useMemo(() => {
    if (!selected) return null;
    const key = articleKey(selected.article_id);
    const s = new Set([key]);
    for (const l of links) {
      if (l.from === key) s.add(l.to);
      if (l.to === key) s.add(l.from);
    }
    return s;
  }, [selected, links]);

  // A template-only check (drafted/demo contract) has no citations block:
  // reading it unguarded crashed the whole Law tab.
  const citations = lawCheck.citations;
  const amendedNotFolded = articles.some((a) => a.amended_by.length > 0 && a.consolidated === false);
  const unreviewed = articles.some((a) => a.review_status !== "reviewed");

  return (
    <div className="flex flex-col gap-4">
      <Island>
        <div className="flex items-center gap-3 mb-4">
          <GavelIcon className="size-5" />
          <h3 className="text-lg font-semibold">Law used by the last check</h3>
        </div>
        <dl className="grid grid-cols-2 md:grid-cols-5 gap-3">
          <Stat label="Jurisdiction" value={lawCheck.jurisdiction ?? "—"} />
          <Stat label="Articles compared" value={lawCheck.articles ?? articles.length} />
          <Stat
            label="Citations verified"
            value={citations ? `${citations.kept} of ${citations.checked}` : "—"}
          />
          <Stat label="Citations removed" value={citations?.dropped ?? "—"} />
          <Stat label="Legal limits breached" value={lawCheck.rule_findings} />
        </dl>
        <div className="flex flex-col gap-2 mt-4 empty:hidden">
          {lawCheck.coverage === "partial" && (
            <Notice tone="amber" icon={<WarningIcon className="size-4 shrink-0" />}>
              Checked against {countryName(lawCheck.jurisdiction) || lawCheck.jurisdiction} overriding rules only.{" "}
              {countryName(lawCheck.not_covered_law) || lawCheck.not_covered_law} law, which governs the contract, is not
              covered. This is not a compliance result for the contract as a whole.
            </Notice>
          )}
          {lawCheck.coverage === "assumed" && lawCheck.coverage_reason && !lawCheck.skipped && (
            <Notice tone="gray" icon={<InfoIcon className="size-4 shrink-0" />}>
              {lawCheck.coverage_reason.charAt(0).toUpperCase() + lawCheck.coverage_reason.slice(1)}.
            </Notice>
          )}
          {lawCheck.failed && lawCheck.skipped && (
            <Notice tone="red" icon={<XCircleIcon className="size-4 shrink-0" />}>
              The law check could not run: {lawCheck.skipped}. This result does not cover the law.
            </Notice>
          )}
          {!lawCheck.failed && lawCheck.skipped && (
            <Notice tone="gray" icon={<InfoIcon className="size-4 shrink-0" />}>
              Law was not checked: {lawCheck.skipped}.
            </Notice>
          )}
          {citations && citations.dropped > 0 && (
            <Notice tone="amber" icon={<WarningIcon className="size-4 shrink-0" />}>
              {citations.dropped} citation(s) from the AI did not match the official text given to the check
              and were removed
              {citations.uncited.length > 0 &&
                `; ${citations.uncited.length} finding(s) are left without a verified legal basis`}
              .
            </Notice>
          )}
          {unreviewed && articles.length > 0 && (
            <Notice tone="amber" icon={<WarningIcon className="size-4 shrink-0" />}>
              Some article texts are not yet reviewed by a person against the Journal Officiel. Check the official PDF
              before relying on them.
            </Notice>
          )}
          {amendedNotFolded && (
            <Notice tone="gray" icon={<InfoIcon className="size-4 shrink-0" />}>
              Some laws were amended later and the library holds their original text. The amending laws are listed on
              each article.
            </Notice>
          )}
        </div>
      </Island>

      <LegalReview
        lawCheck={lawCheck}
        clauseHeading={clauseHeading}
        onSelectArticle={onSelectArticle}
        onNavigateToClause={onNavigateToClause}
      />

      {articles.length === 0 ? (
        <Island>
          <EmptyState
            title="No article of law matched this contract's clauses."
            body={
              lawCheck.skipped
                ? "The law check did not run, so nothing was compared."
                : "The library may not cover this contract's subject yet."
            }
          />
        </Island>
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)] gap-4 items-start">
          <Island className="min-w-0">
            <div className="flex items-center justify-between gap-3 mb-4 flex-wrap">
              <div className="flex items-center gap-3">
                <TreeStructureIcon className="size-5" />
                <h3 className="text-lg font-semibold">Graph</h3>
              </div>
              <Legend />
            </div>
            <GraphLanes
              clauseIds={clauseIds}
              clauseHeading={clauseHeading}
              retrieved={retrieved}
              others={others}
              links={links}
              lit={lit}
              selectedId={selected?.article_id}
              citingFindings={citingFindings}
              onSelect={(id) => onSelectArticle(id === selected?.article_id ? undefined : id)}
              onNavigateToClause={onNavigateToClause}
            />
          </Island>
          <ArticlePanel
            article={selected}
            byId={byId}
            edges={edges}
            findings={selected ? citingFindings.get(selected.article_id) ?? [] : []}
            onSelect={onSelectArticle}
          />
        </div>
      )}
    </div>
  );
}

function GraphLanes({
  clauseIds,
  clauseHeading,
  retrieved,
  others,
  links,
  lit,
  selectedId,
  citingFindings,
  onSelect,
  onNavigateToClause,
}: {
  clauseIds: string[];
  clauseHeading: Map<string, string | undefined>;
  retrieved: LawSliceArticle[];
  others: LawSliceArticle[];
  links: Link[];
  lit: Set<string> | null;
  selectedId?: string;
  citingFindings: Map<string, LawSliceFinding[]>;
  onSelect: (id: string) => void;
  onNavigateToClause?: (clauseId: string) => void;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const paths = useConnectorPaths(containerRef, links);
  const dim = (key: string) => lit !== null && !lit.has(key);

  return (
    <div className="overflow-x-auto">
      <div ref={containerRef} className="relative grid grid-cols-3 gap-x-10 min-w-[640px]">
        <svg className="absolute inset-0 size-full pointer-events-none overflow-visible" aria-hidden="true">
          {paths.map((p) => {
            const on = lit === null || (lit.has(p.from) && lit.has(p.to));
            return (
              <path
                key={`${p.from}->${p.to}`}
                d={p.d}
                fill="none"
                className={cn(
                  "transition-[stroke-opacity] duration-300",
                  p.kind === "amends" ? "stroke-foreground/60" : p.kind === "refers" ? "stroke-blue-500" : "stroke-primary",
                )}
                strokeWidth={on && lit !== null ? 2 : 1.5}
                strokeOpacity={on ? 0.9 : 0.12}
                strokeDasharray={p.kind === "refers" || p.kind === "cited" ? "4 4" : p.kind === "amends" ? "10 3 2 3" : undefined}
              />
            );
          })}
        </svg>

        <Lane title="Clauses">
          {clauseIds.map((id) => (
            <div
              key={id}
              data-node={clauseKey(id)}
              className={cn(
                "relative rounded-lg border bg-card p-3 transition-opacity duration-300",
                dim(clauseKey(id)) && "opacity-40",
              )}
            >
              <div className="flex items-center gap-2">
                <FileTextIcon className="size-4 text-muted-foreground shrink-0" />
                {onNavigateToClause ? (
                  <button
                    type="button"
                    onClick={() => onNavigateToClause(id)}
                    className="text-sm font-medium hover:underline text-start focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-orange-700/60 rounded-full"
                  >
                    Clause {id}
                  </button>
                ) : (
                  <span className="text-sm font-medium">Clause {id}</span>
                )}
              </div>
              {clauseHeading.get(id) && (
                <p dir="auto" className="text-xs text-muted-foreground mt-1 line-clamp-2">
                  {clauseHeading.get(id)}
                </p>
              )}
            </div>
          ))}
        </Lane>

        <Lane title="Retrieved for the clause">
          {retrieved.map((a) => (
            <ArticleNode
              key={a.article_id}
              article={a}
              selected={a.article_id === selectedId}
              dimmed={dim(articleKey(a.article_id))}
              findings={citingFindings.get(a.article_id) ?? []}
              onSelect={onSelect}
            />
          ))}
        </Lane>

        <Lane title={others.some((a) => a.role === "checklist") ? "Referenced, cited by a rule or the checklist" : "Referenced, or cited by a rule"}>
          {others.length === 0 ? (
            <p className="text-xs text-muted-foreground">None.</p>
          ) : (
            others.map((a) => (
              <ArticleNode
                key={a.article_id}
                article={a}
                selected={a.article_id === selectedId}
                dimmed={dim(articleKey(a.article_id))}
                findings={citingFindings.get(a.article_id) ?? []}
                onSelect={onSelect}
              />
            ))
          )}
        </Lane>
      </div>
    </div>
  );
}

function ArticleNode({
  article,
  selected,
  dimmed,
  findings,
  onSelect,
}: {
  article: LawSliceArticle;
  selected: boolean;
  dimmed: boolean;
  findings: LawSliceFinding[];
  onSelect: (id: string) => void;
}) {
  const preview = article.text_fr || article.text_ar || "";
  return (
    <button
      type="button"
      data-node={articleKey(article.article_id)}
      onClick={() => onSelect(article.article_id)}
      aria-pressed={selected}
      className={cn(
        "relative w-full text-start rounded-lg border bg-card p-3 transition-[opacity,border-color,background-color] duration-300",
        "hover:border-primary/40 hover:bg-primary/5 focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-orange-700/60",
        selected && "border-primary bg-primary/5",
        dimmed && "opacity-40",
        article.repealed && "border-dashed",
      )}
    >
      <div className="flex items-center gap-2">
        <GavelIcon className="size-4 text-muted-foreground shrink-0" />
        <span className="text-sm font-medium truncate">{articleTitle(article)}</span>
      </div>
      <p {...langProps(preview)} className="text-xs text-muted-foreground mt-1 line-clamp-2">
        {preview}
      </p>
      {(findings.length > 0 || article.replaced) && (
        <div className="flex items-center gap-1.5 mt-2 flex-wrap">
          {findings.length > 0 && (
            <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-muted text-foreground tabular-nums">
              Cited by {findings.length} finding{findings.length > 1 ? "s" : ""}
            </span>
          )}
          {article.replaced && (
            <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-amber-500/10 text-amber-700">
              Current version
            </span>
          )}
        </div>
      )}
    </button>
  );
}

function ArticlePanel({
  article,
  byId,
  edges,
  findings,
  onSelect,
}: {
  article?: LawSliceArticle;
  byId: Map<string, LawSliceArticle>;
  edges: { from: string; to: string; type: "REFERS_TO" | "AMENDED_BY" }[];
  findings: LawSliceFinding[];
  onSelect: (id: string | undefined) => void;
}) {
  if (!article) {
    return (
      <Island className="xl:sticky xl:top-24">
        <EmptyState title="Select an article" body="Choose an article in the graph to read its official text, references and the findings that cite it." />
      </Island>
    );
  }
  const refersTo = edges.filter((e) => e.from === article.article_id && e.type === "REFERS_TO").map((e) => e.to);
  const referredBy = edges.filter((e) => e.to === article.article_id && e.type === "REFERS_TO").map((e) => e.from);
  const signed = signedOn(article.signature_date);
  return (
    // Capped to the viewport so a long article scrolls inside the panel, not past it.
    <Island className="xl:sticky xl:top-24 xl:max-h-[calc(100vh-8rem)] xl:overflow-y-auto flex flex-col gap-4">
      <div className="flex flex-col gap-2">
        <div className="flex items-start justify-between gap-3">
          <h3 className="text-lg font-semibold text-balance">{articleTitle(article)}</h3>
          <Button variant="ghost" size="sm" onClick={() => onSelect(undefined)}>
            Clear
          </Button>
        </div>
        {article.law_title && (
          <p {...langProps(article.law_title)} className="text-sm text-muted-foreground text-pretty">
            {article.law_title}
          </p>
        )}
        <div className="flex items-center gap-2 flex-wrap">
          <ForceChip article={article} />
          <NatureChip nature={article.nature} />
          <ReviewChip status={article.review_status} />
        </div>
        <div className="flex items-center gap-x-3 gap-y-1 flex-wrap text-xs text-muted-foreground">
          {article.jo_ref && <span>{article.jo_ref}</span>}
          {signed && <span>Signed {signed}</span>}
          <SourceLinks article={article} title={`Article ${articleNumber(article)} — ${article.law_label ?? lawIdLabel(article.law_id)}`} />
        </div>
        {article.wording_of && (
          <Notice tone="gray" icon={<InfoIcon className="size-4 shrink-0" />}>
            Text in force, as amended by {lawIdLabel(article.wording_of)}. The JO link opens the issue that published this wording.
          </Notice>
        )}
        {article.amended_by.length > 0 && article.consolidated === false && (
          <Notice tone="gray" icon={<InfoIcon className="size-4 shrink-0" />}>
            Original text. Later amended by {article.amended_by.map(lawIdLabel).join(", ")}, not yet folded into this text.
          </Notice>
        )}
        {article.reading_note && (
          <Notice tone="amber" icon={<WarningIcon className="size-4 shrink-0" />}>
            <span lang="fr">{article.reading_note}</span>
          </Notice>
        )}
      </div>

      {article.text_fr && (
        <section className="flex flex-col gap-1.5">
          <h4 className="text-xs font-semibold text-muted-foreground uppercase">French</h4>
          <p dir="ltr" lang="fr" className="text-sm max-w-prose text-pretty">
            {article.text_fr}
          </p>
        </section>
      )}
      {article.text_ar && (
        <section className="flex flex-col gap-1.5">
          <h4 className="text-xs font-semibold text-muted-foreground uppercase">Arabic</h4>
          {article.needs_review_ar && article.needs_review_ar.length > 0 && (
            <Notice tone="amber" icon={<WarningIcon className="size-4 shrink-0" />}>
              The Arabic extraction has known defects ({article.needs_review_ar.join(", ")}). Read the official PDF.
            </Notice>
          )}
          <p dir="rtl" lang="ar" className="text-base leading-8 max-w-prose text-pretty">
            {article.text_ar}
          </p>
        </section>
      )}

      {(refersTo.length > 0 || referredBy.length > 0) && (
        <section className="flex flex-col gap-1.5">
          <h4 className="text-xs font-semibold text-muted-foreground uppercase">References</h4>
          <div className="flex flex-wrap gap-1.5">
            {refersTo.map((id) => (
              <RefChip key={`to-${id}`} label={`Refers to ${shortTitle(byId.get(id), id)}`} onClick={() => onSelect(id)} />
            ))}
            {referredBy.map((id) => (
              <RefChip key={`by-${id}`} label={`Cited by ${shortTitle(byId.get(id), id)}`} onClick={() => onSelect(id)} />
            ))}
          </div>
        </section>
      )}

      <section className="flex flex-col gap-1.5">
        <h4 className="text-xs font-semibold text-muted-foreground uppercase">Findings citing it</h4>
        {findings.length === 0 ? (
          <p className="text-sm text-muted-foreground">No finding cites this article.</p>
        ) : (
          <ul className="flex flex-col gap-1.5">
            {findings.map((f) => (
              <li key={f.finding_id} className="flex items-center gap-2 text-sm">
                <span
                  className={cn(
                    "inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium capitalize",
                    SEVERITY_TEXT[f.severity] ?? "bg-muted text-foreground",
                  )}
                >
                  {f.severity}
                </span>
                <span className="min-w-0 truncate">{f.title}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </Island>
  );
}

// "DZ-LOI-18-07-art-39" → "Loi 18-07, art. 39": the checklist names its
// articles by id, and the graph slice may not hold the ones never cited.
function articleLabelFromId(id: string) {
  const m = id.match(/^(.*)-art-(\d+)$/);
  return m ? `${lawIdLabel(m[1])}, art. ${m[2]}` : id;
}

function shortTitle(article: LawSliceArticle | undefined, id: string) {
  return article ? `art. ${article.number}` : id;
}

function RefChip({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-medium bg-muted text-foreground hover:bg-primary/10 focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-orange-700/60 transition-colors"
    >
      {label}
    </button>
  );
}

function Legend() {
  const items = [
    { label: "Retrieved", line: "stroke-primary", dash: undefined },
    { label: "Cited by a rule", line: "stroke-primary", dash: "4 4" },
    { label: "Refers to", line: "stroke-blue-500", dash: "4 4" },
    { label: "Amended by", line: "stroke-foreground/60", dash: "10 3 2 3" },
  ];
  return (
    <ul className="flex items-center gap-3 flex-wrap text-xs text-muted-foreground">
      {items.map((i) => (
        <li key={i.label} className="inline-flex items-center gap-1.5">
          <svg width="20" height="6" aria-hidden="true">
            <line x1="0" y1="3" x2="20" y2="3" className={i.line} strokeWidth="2" strokeDasharray={i.dash} />
          </svg>
          {i.label}
        </li>
      ))}
    </ul>
  );
}

function Lane({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-3 min-w-0">
      <h4 className="text-xs font-semibold text-muted-foreground uppercase">{title}</h4>
      {children}
    </div>
  );
}

const CHECKLIST_STATUS: Record<string, { label: string; tone: string }> = {
  present: { label: "Present", tone: "bg-green-500/10 text-green-700" },
  absent: { label: "Missing", tone: "bg-red-500/10 text-red-700" },
  not_applicable: { label: "Does not apply", tone: "bg-muted text-foreground" },
  unanswered: { label: "Not answered", tone: "bg-amber-500/10 text-amber-700" },
  not_checked: { label: "Not checked", tone: "bg-amber-500/10 text-amber-700" },
};

/** FR-LAW-14/15: what the legal review of the last check did: per-clause
 * verdicts over the retrieved articles, and the mandatory elements the law
 * requires. A failed part says so; nothing is shown as checked that wasn't. */
function LegalReview({
  lawCheck,
  clauseHeading,
  onSelectArticle,
  onNavigateToClause,
}: {
  lawCheck: NonNullable<ContractDocument["law_check"]>;
  clauseHeading: Map<string, string | undefined>;
  onSelectArticle: (articleId: string | undefined) => void;
  onNavigateToClause?: (clauseId: string) => void;
}) {
  const r = lawCheck.reasoning;
  const c = lawCheck.checklist;
  // Checks from before the legal review existed carry neither report.
  if (!r && !c) return null;
  const v = r?.verdicts;
  const problems = v ? v.void + v.reducible_by_judge + v.missing_mandatory : 0;
  return (
    <Island>
      <div className="flex items-center gap-3 mb-4">
        <ScalesIcon className="size-5" />
        <h3 className="text-lg font-semibold">Legal review</h3>
      </div>
      {r && (r.status === "done" || r.status === "partial") && v && (
        <dl className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <Stat label="Clauses reviewed" value={(r.clauses ?? 0) - (r.not_checked?.length ?? 0)} />
          <Stat label="Problems under the law" value={problems} />
          <Stat label="Allowed departures" value={v.deviation_allowed} />
          <Stat label="Answers removed" value={r.dropped?.length ?? 0} />
        </dl>
      )}
      <div className="flex flex-col gap-2 mt-4 first:mt-0 empty:hidden">
        {r?.status === "skipped" && (
          <Notice tone="gray" icon={<InfoIcon className="size-4 shrink-0" />}>
            Clauses were not reviewed against the law: {r.reason}.
          </Notice>
        )}
        {r?.status === "failed" && (
          <Notice tone="red" icon={<XCircleIcon className="size-4 shrink-0" />}>
            The legal review could not run{r.errors?.[0] ? `: ${r.errors[0]}` : ""}. No clause was cleared by it.
          </Notice>
        )}
        {r?.status === "partial" && (
          <Notice tone="amber" icon={<WarningIcon className="size-4 shrink-0" />}>
            The legal review is partial:
            {r.not_checked?.length ? ` ${r.not_checked.length} clause(s) were not checked` : ""}
            {r.not_checked?.length && r.unanswered?.length ? ";" : ""}
            {r.unanswered?.length ? ` the AI gave no answer for ${r.unanswered.length} clause(s)` : ""}.
          </Notice>
        )}
        {(r?.suppletive_downgraded ?? 0) > 0 && (
          <Notice tone="gray" icon={<InfoIcon className="size-4 shrink-0" />}>
            {r!.suppletive_downgraded} departure(s) from a suppletive article were kept as allowed: the parties may set
            those articles aside.
          </Notice>
        )}
        {(r?.dropped?.length ?? 0) > 0 && (
          <Notice tone="amber" icon={<WarningIcon className="size-4 shrink-0" />}>
            {r!.dropped!.length} answer(s) from the AI cited an article it was not given for that clause, or a quote
            that is not in the article, and were removed.
          </Notice>
        )}
      </div>

      <section className="flex flex-col gap-2 mt-6">
        <h4 className="text-xs font-semibold text-muted-foreground uppercase">Mandatory elements</h4>
        {c?.status === "skipped" && <p className="text-sm text-muted-foreground">No checklist: {c.reason}.</p>}
        {c?.status === "failed" && (
          <Notice tone="red" icon={<XCircleIcon className="size-4 shrink-0" />}>
            The checklist could not run{c.error ? `: ${c.error}` : ""}. No element was confirmed.
          </Notice>
        )}
        {c?.elements && c.elements.length > 0 && (
          <ul className="flex flex-col divide-y rounded-lg border">
            {c.elements.map((el) => {
              const st = CHECKLIST_STATUS[el.status] ?? CHECKLIST_STATUS.unanswered;
              return (
                <li key={el.key} className="flex items-start justify-between gap-3 p-3 text-sm">
                  <div className="flex flex-1 flex-col gap-1 min-w-0">
                    <span className="text-pretty">{el.element}</span>
                    {el.element_ar && (
                      <span dir="rtl" lang="ar" className="self-stretch text-pretty text-muted-foreground">
                        {el.element_ar}
                      </span>
                    )}
                    <span className="flex items-center gap-3 flex-wrap text-xs">
                      <button
                        type="button"
                        className="text-blue-700 hover:underline"
                        onClick={() => onSelectArticle(el.article_id)}
                      >
                        {articleLabelFromId(el.article_id)}
                      </button>
                      {el.clause_id && onNavigateToClause && (
                        <button
                          type="button"
                          className="text-blue-700 hover:underline"
                          onClick={() => onNavigateToClause(el.clause_id!)}
                        >
                          Clause {el.clause_id}
                          {clauseHeading.get(el.clause_id) ? ` · ${clauseHeading.get(el.clause_id)}` : ""}
                        </button>
                      )}
                    </span>
                  </div>
                  <span className={cn("shrink-0 px-2 py-0.5 rounded-full text-xs font-medium", st.tone)}>{st.label}</span>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </Island>
  );
}

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-lg bg-muted/40 p-3">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-lg font-semibold tabular-nums">{value}</dd>
    </div>
  );
}

function Notice({ tone, icon, children }: { tone: "red" | "amber" | "gray"; icon: React.ReactNode; children: React.ReactNode }) {
  return (
    <p
      className={cn(
        "flex items-start gap-2 rounded-lg p-3 text-sm",
        tone === "red" && "bg-red-500/10 text-red-700",
        tone === "amber" && "bg-amber-500/10 text-amber-700",
        tone === "gray" && "bg-muted text-foreground",
      )}
    >
      {icon}
      <span className="text-pretty">{children}</span>
    </p>
  );
}

function Island({ children, className }: { children: React.ReactNode; className?: string }) {
  return <div className={cn("p-6 border rounded-xl shadow-island bg-card", className)}>{children}</div>;
}

function EmptyState({ title, body }: { title: string; body: string }) {
  return (
    <div className="flex flex-col items-center gap-2 py-10 text-center">
      <GavelIcon className="size-10 text-muted-foreground" />
      <p className="text-sm font-medium">{title}</p>
      <p className="text-sm text-muted-foreground max-w-prose">{body}</p>
    </div>
  );
}

function LawSkeleton() {
  return (
    <div className="flex flex-col gap-4" aria-busy="true" aria-label="Loading the law used by this check">
      <Island>
        <div className="h-6 w-56 bg-muted rounded-full mb-4" />
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="h-16 bg-muted rounded-lg" />
          ))}
        </div>
      </Island>
      <Island>
        <div className="grid grid-cols-3 gap-10">
          {Array.from({ length: 3 }).map((_, i) => (
            <div key={i} className="flex flex-col gap-3">
              <div className="h-4 w-24 bg-muted rounded-full" />
              <div className="h-20 bg-muted rounded-lg" />
              <div className="h-20 bg-muted rounded-lg" />
            </div>
          ))}
        </div>
      </Island>
    </div>
  );
}

/** Curves between `[data-node]` elements of the container, recomputed when
 * it resizes. Lane to lane: right edge to left edge. Within a lane (a
 * reference between two retrieved articles): an arc on the right side. */
function useConnectorPaths(containerRef: React.RefObject<HTMLDivElement | null>, links: Link[]) {
  const [paths, setPaths] = useState<(Link & { d: string })[]>([]);
  const measure = useCallback(() => {
    const root = containerRef.current;
    if (!root) return;
    const box = root.getBoundingClientRect();
    const rect = (key: string) => {
      const el = root.querySelector<HTMLElement>(`[data-node="${CSS.escape(key)}"]`);
      if (!el) return null;
      const r = el.getBoundingClientRect();
      return { left: r.left - box.left, right: r.right - box.left, mid: r.top - box.top + r.height / 2 };
    };
    const out: (Link & { d: string })[] = [];
    for (const l of links) {
      const a = rect(l.from);
      const b = rect(l.to);
      if (!a || !b) continue;
      let d: string;
      if (Math.abs(a.left - b.left) < 4) {
        const x = a.right;
        const bend = 28;
        d = `M ${x} ${a.mid} C ${x + bend} ${a.mid}, ${x + bend} ${b.mid}, ${x} ${b.mid}`;
      } else {
        const [s, t] = a.left < b.left ? [a, b] : [b, a];
        const dx = (t.left - s.right) / 2;
        d = `M ${s.right} ${s.mid} C ${s.right + dx} ${s.mid}, ${t.left - dx} ${t.mid}, ${t.left} ${t.mid}`;
      }
      out.push({ ...l, d });
    }
    setPaths(out);
  }, [containerRef, links]);

  useLayoutEffect(() => {
    measure();
    const root = containerRef.current;
    if (!root) return;
    const ro = new ResizeObserver(() => measure());
    ro.observe(root);
    return () => ro.disconnect();
  }, [measure, containerRef]);

  return paths;
}

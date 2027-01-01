import { ArrowSquareOutIcon, GavelIcon, ScalesIcon } from "@phosphor-icons/react";
import type { ChatCitation, ChatLawSource } from "@/actions/chat";
import { langProps, lawIdLabel } from "@/components/contracts/law-citation";
import { ViewJoPageButton } from "@/components/law/jo-page-viewer";

/** The verified sources of one answer, numbered like their chips in the
 * text: the article's own words from the law library (FR and AR), its JO
 * link, and whether it was amended or repealed. */
export function LawSources({ citations }: { citations: ChatCitation[] }) {
  const seen = new Set<string>();
  const sources = citations.filter((c) => c.verified && c.source && !seen.has(c.id) && seen.add(c.id));
  const removed = citations.filter((c) => !c.verified).length;
  if (!sources.length && !removed) return null;
  return (
    <div className="mt-3 border-t pt-3 space-y-2">
      {sources.map((c, i) =>
        c.id.startsWith("JO-") ? (
          <JournalCard key={c.id} n={i + 1} source={c.source!} />
        ) : (
          <ArticleCard key={c.id} n={i + 1} source={c.source!} quote={c.quote} />
        ),
      )}
      {removed > 0 && (
        <p className="text-xs text-muted-foreground">
          {removed === 1 ? "1 citation was" : `${removed} citations were`} removed: not found in the texts the law tools returned.
        </p>
      )}
    </div>
  );
}

function Excerpt({ text }: { text?: string | null }) {
  if (!text) return null;
  return (
    <p className="text-xs leading-relaxed text-muted-foreground line-clamp-4" {...langProps(text)}>
      {text}
    </p>
  );
}

function SourceLink({ href, label }: { href?: string | null; label: string }) {
  if (!href) return null;
  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      className="inline-flex items-center gap-1 text-[11px] font-medium text-primary hover:underline"
    >
      {label}
      <ArrowSquareOutIcon className="size-3" aria-hidden />
    </a>
  );
}

function ArticleCard({ n, source, quote }: { n: number; source: ChatLawSource; quote: string | null }) {
  const law = source.law_id ? lawIdLabel(source.law_id) : "";
  const arabicFirst = !!quote && langProps(quote).dir === "rtl";
  return (
    <div id={`source-${n}`} className="rounded-lg border bg-background p-3 space-y-1.5 scroll-mt-4">
      <div className="flex items-start gap-2">
        <span className="mt-0.5 inline-flex size-4 shrink-0 items-center justify-center rounded bg-orange-500/10 text-[10px] font-semibold text-orange-700">
          {n}
        </span>
        <div className="min-w-0">
          <p className="text-xs font-semibold text-foreground">
            <GavelIcon className="me-1 inline size-3.5 text-orange-700" aria-hidden />
            Article {source.article} — {law}
          </p>
          {source.law_title && <p className="text-[11px] text-muted-foreground line-clamp-1">{source.law_title}</p>}
        </div>
      </div>
      <div className="flex flex-wrap gap-1.5">
        {source.in_force === false && (
          <span className="rounded-full bg-destructive/10 px-1.5 text-[11px] font-medium text-destructive">Repealed</span>
        )}
        {source.wording_of && (
          <span className="rounded-full bg-emerald-500/10 px-1.5 text-[11px] font-medium text-emerald-700">
            As amended by {lawIdLabel(source.wording_of)}
          </span>
        )}
        {!!source.amended_since?.length && (
          <span className="rounded-full bg-amber-500/10 px-1.5 text-[11px] font-medium text-amber-700">
            Original text; law since amended by {source.amended_since.map(lawIdLabel).join(", ")}
          </span>
        )}
      </div>
      {source.reading_note && (
        <p lang="fr" className="text-xs text-amber-700 text-pretty">
          {source.reading_note}
        </p>
      )}
      {arabicFirst ? <Excerpt text={source.text_ar} /> : <Excerpt text={source.text_fr ?? source.text_ar} />}
      {arabicFirst ? <Excerpt text={source.text_fr} /> : source.text_fr && <Excerpt text={source.text_ar} />}
      <div className="flex flex-wrap items-center gap-3">
        <ViewJoPageButton
          url={arabicFirst ? source.source_url_ar ?? source.source_url_fr : source.source_url_fr ?? source.source_url_ar}
          quote={quote}
          title={`Article ${source.article} — ${law}`}
        />
        <SourceLink href={source.source_url_fr} label="JO (FR)" />
        <SourceLink href={source.source_url_ar} label="JO (AR)" />
      </div>
    </div>
  );
}

function JournalCard({ n, source }: { n: number; source: ChatLawSource }) {
  return (
    <div id={`source-${n}`} className="rounded-lg border bg-background p-3 space-y-1.5 scroll-mt-4">
      <div className="flex items-start gap-2">
        <span className="mt-0.5 inline-flex size-4 shrink-0 items-center justify-center rounded bg-orange-500/10 text-[10px] font-semibold text-orange-700">
          {n}
        </span>
        <div className="min-w-0">
          <p className="text-xs font-semibold text-foreground" {...langProps(source.title)}>
            <ScalesIcon className="me-1 inline size-3.5 text-orange-700" aria-hidden />
            {source.heading || source.title}
          </p>
          <p className="text-[11px] text-muted-foreground">
            Journal Officiel{source.year ? `, ${source.year}` : ""} · not reviewed article by article
          </p>
        </div>
      </div>
      <Excerpt text={source.excerpt} />
      <div className="flex flex-wrap items-center gap-3">
        <ViewJoPageButton url={source.source_url} quote={null} title={source.heading || source.title || "Journal Officiel"} />
        <SourceLink href={source.source_url} label="Journal Officiel" />
      </div>
    </div>
  );
}

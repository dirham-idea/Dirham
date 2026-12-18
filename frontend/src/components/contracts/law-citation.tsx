import {
  ArrowSquareOutIcon,
  GavelIcon,
  SealCheckIcon,
  SealWarningIcon,
} from "@phosphor-icons/react";
import { formatDate } from "date-fns";
import type { LawReference, LawSliceArticle } from "@/actions/contracts";
import { cn } from "@/lib/utils";
import { ViewJoPageButton } from "@/components/law/jo-page-viewer";

const ARABIC = /[؀-ۿ]/;

export function isArabic(text?: string | null): boolean {
  return !!text && ARABIC.test(text);
}

// Arabic law text is read right to left; `lang` also picks a font with
// Arabic glyphs (Inter has none).
export function langProps(text?: string | null) {
  return isArabic(text) ? ({ dir: "rtl", lang: "ar" } as const) : ({ dir: "auto" } as const);
}

const KIND_LABELS: Record<string, string> = {
  LOI: "Loi", LO: "Loi organique", ORD: "Ordonnance", DL: "Décret législatif",
  DP: "Décret présidentiel", DE: "Décret exécutif", D: "Décret", ARR: "Arrêté", AI: "Arrêté interministériel",
};

// "DZ-LOI-25-11" → "Loi 25-11" (law ids: services/law_source_builder.py).
export function lawIdLabel(lawId: string): string {
  const m = /^[A-Z]{2}-([A-Z]+)-(.+)$/.exec(lawId);
  return m && KIND_LABELS[m[1]] ? `${KIND_LABELS[m[1]]} ${m[2]}` : lawId;
}

export function articleNumber(article: Pick<LawSliceArticle, "number" | "label">): string {
  return article.label ?? (article.number != null ? String(article.number) : "?");
}

export function articleTitle(article: Pick<LawSliceArticle, "law_label" | "law_id" | "number" | "label">) {
  return `${article.law_label ?? article.law_id} · Article ${articleNumber(article)}`;
}

// Where the wording comes from: an amending law that rewrote or inserted
// the article, or a later amendment not folded into the text yet (then the
// text shown may no longer be the one in force).
export function wordingNote(
  article: Pick<LawSliceArticle, "wording_of" | "amended_by" | "consolidated">,
): { text: string; outdated: boolean } | null {
  if (article.wording_of) return { text: `As amended by ${lawIdLabel(article.wording_of)}`, outdated: false };
  if (article.amended_by?.length && !article.consolidated)
    return {
      text: `Original text; law since amended by ${article.amended_by.map(lawIdLabel).join(", ")}`,
      outdated: true,
    };
  return null;
}

/** One line a reader can quote: "Article 7 — Loi 18-07 : « … »". Shown on
 * the finding row itself, so the legal basis is visible before opening it. */
export function CitationLine({
  reference,
  article,
}: {
  reference: LawReference;
  article: LawSliceArticle | undefined;
}) {
  const num = article ? articleNumber(article) : reference.article_id.replace(/^.*-art-/, "").replace(/-/g, " ");
  const law = article?.law_label ?? lawIdLabel(reference.article_id.replace(/-art-.*$/, ""));
  const note = article ? wordingNote(article) : null;
  const quote = reference.quote ?? "";
  return (
    <span className="flex items-start gap-1.5 text-xs text-start w-full">
      <GavelIcon className="size-3.5 mt-0.5 shrink-0 text-orange-700" aria-hidden />
      <span className="min-w-0">
        <span className="font-semibold text-foreground">
          Article {num} — {law}
        </span>
        {quote && (
          <span className="text-muted-foreground" {...langProps(quote)}>
            {" "}: « {quote.length > 220 ? `${quote.slice(0, 217).trimEnd()}…` : quote} »
          </span>
        )}
        {note?.outdated && (
          <span className="ms-1.5 inline-flex items-center rounded-full bg-amber-500/10 px-1.5 text-[11px] font-medium text-amber-700">
            {note.text}
          </span>
        )}
      </span>
    </span>
  );
}

export function signedOn(date?: string | null): string | null {
  if (!date) return null;
  const d = new Date(date);
  return Number.isNaN(d.getTime()) ? null : formatDate(d, "MMM d, yyyy");
}

// The text's review state (FR-LAW-04): only "reviewed" was checked by a person.
export function ReviewChip({ status }: { status: LawSliceArticle["review_status"] }) {
  const reviewed = status === "reviewed";
  const label = reviewed ? "Reviewed text" : status === "machine_verified" ? "Machine-checked text" : "Draft text";
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium",
        reviewed ? "bg-green-500/10 text-green-700" : "bg-amber-500/10 text-amber-700",
      )}
      title={reviewed ? "Checked against the Journal Officiel by a person" : "Not yet reviewed by a person against the Journal Officiel"}
    >
      {reviewed ? <SealCheckIcon className="size-3.5" /> : <SealWarningIcon className="size-3.5" />}
      {label}
    </span>
  );
}

export function ForceChip({ article }: { article: Pick<LawSliceArticle, "repealed" | "in_force"> }) {
  const inForce = !article.repealed && article.in_force !== false;
  return (
    <span
      className={cn(
        "inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium",
        inForce ? "bg-green-500/10 text-green-700" : "bg-red-500/10 text-red-700",
      )}
    >
      {inForce ? "In force" : "Repealed"}
    </span>
  );
}

// FR-LAW-14: whether a contract can set the article aside.
export function NatureChip({ nature }: { nature?: LawSliceArticle["nature"] }) {
  if (!nature) return null;
  return (
    <span
      className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-muted text-foreground"
      title={
        nature === "imperative"
          ? "Binds the parties whatever the contract says (d'ordre public)"
          : "Applies only when the contract says nothing else; the parties may set it aside"
      }
    >
      {nature === "imperative" ? "Imperative" : "Suppletive"}
    </span>
  );
}

export function SourceLinks({
  article,
  quote,
  title = "Journal Officiel",
}: {
  article: Pick<LawSliceArticle, "source_url_fr" | "source_url_ar">;
  /** Highlighted on the real page when given. */
  quote?: string | null;
  title?: string;
}) {
  const arabic = !!quote && isArabic(quote);
  const pageUrl = arabic ? article.source_url_ar ?? article.source_url_fr : article.source_url_fr ?? article.source_url_ar;
  const links = [
    { url: article.source_url_fr, label: "JO (FR)" },
    { url: article.source_url_ar, label: "JO (AR)" },
  ].filter((l) => l.url);
  if (!links.length) return null;
  return (
    <span className="inline-flex items-center gap-3">
      <ViewJoPageButton url={pageUrl} quote={quote} title={title} />
      {links.map((l) => (
        <a
          key={l.label}
          href={l.url!}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 text-xs font-medium text-orange-700 hover:underline focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-orange-700/60 rounded-full"
        >
          {l.label}
          <ArrowSquareOutIcon className="size-3.5" />
          <span className="sr-only">(opens the official PDF in a new tab)</span>
        </a>
      ))}
    </span>
  );
}

/** One verified law citation of a finding (FR-LAW-08): the article, the
 * quote in its own language, the JO reference, dates and the official link.
 * `article` is undefined while the law slice loads or when it failed; the
 * citation itself (verified by the backend) is still shown. */
export function LawCitation({
  reference,
  article,
  onOpen,
}: {
  reference: LawReference;
  article?: LawSliceArticle;
  onOpen?: (articleId: string) => void;
}) {
  const signed = signedOn(article?.signature_date);
  return (
    <div className="p-3 rounded-lg border bg-muted/30 flex flex-col gap-2">
      <div className="flex items-center gap-2 flex-wrap">
        <GavelIcon className="size-4 text-muted-foreground shrink-0" />
        {onOpen ? (
          <button
            type="button"
            onClick={() => onOpen(reference.article_id)}
            className="text-sm font-medium text-foreground hover:underline text-start focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-orange-700/60 rounded-full"
          >
            {article ? articleTitle(article) : reference.article_id}
          </button>
        ) : (
          <span className="text-sm font-medium">{article ? articleTitle(article) : reference.article_id}</span>
        )}
        {article && <ReviewChip status={article.review_status} />}
        {article && <ForceChip article={article} />}
        {article && <NatureChip nature={article.nature} />}
      </div>
      {reference.quote && (
        <blockquote
          {...langProps(reference.quote)}
          className="text-sm text-foreground/90 border-s-2 border-primary/50 ps-3 max-w-prose me-auto text-pretty"
        >
          {reference.quote}
        </blockquote>
      )}
      {reference.quote_ar && reference.quote_ar !== reference.quote && (
        <blockquote
          dir="rtl"
          lang="ar"
          className="text-sm text-foreground/90 border-s-2 border-primary/50 ps-3 max-w-prose me-auto text-pretty"
        >
          {reference.quote_ar}
        </blockquote>
      )}
      {article && (
        <div className="flex items-center gap-x-3 gap-y-1 flex-wrap text-xs text-muted-foreground">
          {article.jo_ref && <span>{article.jo_ref}</span>}
          {signed && <span>Signed {signed}</span>}
          {article.wording_of && <span>As amended by {lawIdLabel(article.wording_of)}</span>}
          {article.amended_by.length > 0 && article.consolidated === false && (
            <span>Original text; later amended by {article.amended_by.map(lawIdLabel).join(", ")}</span>
          )}
          <SourceLinks article={article} quote={reference.quote} title={`Article ${articleNumber(article)} — ${article.law_label ?? lawIdLabel(article.law_id)}`} />
        </div>
      )}
    </div>
  );
}

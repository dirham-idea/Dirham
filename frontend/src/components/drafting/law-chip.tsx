import { Tooltip as TooltipPrimitive } from "radix-ui";
import { ScalesIcon } from "@phosphor-icons/react";
import { articleLabel, type ArticleText } from "@/actions/drafting";
import { cn } from "@/lib/utils";

// Apostrophes differ between the JO text and typed quotes; everything else
// is copied verbatim, so a same-length fold is enough to find the passage.
const fold = (s: string) => s.toLowerCase().replace(/[’`´]/g, "'").replace(/\s/g, " ");

function Highlighted({ text, quote }: { text: string; quote?: string | null }) {
  let at = quote ? fold(text).indexOf(fold(quote)) : -1;
  if (!quote || at < 0) return <>{text}</>;
  // Long article: start a little before the passage so it is in view.
  if (at > 260) {
    // From the start of the passage's line when close, else from a word boundary.
    const line = text.lastIndexOf("\n", at - 1);
    const cut = line > at - 260 ? line + 1 : text.indexOf(" ", at - 200) + 1;
    text = "… " + text.slice(cut);
    at = at - cut + 2;
  }
  return (
    <>
      {text.slice(0, at)}
      <mark className="bg-primary/15 text-foreground rounded-sm px-0.5 -mx-0.5">
        {text.slice(at, at + quote.length)}
      </mark>
      {text.slice(at + quote.length)}
    </>
  );
}

type Tone = "neutral" | "danger" | "success";

const TONES: Record<Tone, string> = {
  neutral: "bg-blue-500/10 text-blue-700 hover:bg-blue-500/15",
  danger: "bg-red-500/10 text-red-700 hover:bg-red-500/15",
  success: "bg-green-500/10 text-green-700 hover:bg-green-500/15",
};

/** A law article as a small pill; hovering shows its text as stored in the
 * law library, with the passage the template relies on marked. */
export function LawChip({
  articleId,
  quote,
  articles,
  tone = "neutral",
  prefix,
  className,
}: {
  articleId: string;
  quote?: string | null;
  articles: Record<string, ArticleText>;
  tone?: Tone;
  prefix?: string;
  className?: string;
}) {
  const article = articles[articleId];
  const chip = (
    <button
      type="button"
      tabIndex={article ? 0 : -1}
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium leading-4 whitespace-nowrap transition-colors cursor-help",
        TONES[tone],
        className,
      )}
    >
      <ScalesIcon className="size-3" weight="bold" />
      {prefix && <span className="opacity-80">{prefix}</span>}
      {articleLabel(articleId)}
    </button>
  );
  if (!article) return chip;
  return (
    <TooltipPrimitive.Root delayDuration={120}>
      <TooltipPrimitive.Trigger asChild>{chip}</TooltipPrimitive.Trigger>
      <TooltipPrimitive.Portal>
        <TooltipPrimitive.Content
          side="top"
          align="start"
          sideOffset={6}
          collisionPadding={16}
          className="z-50 w-[min(26rem,calc(100vw-2rem))] rounded-xl border bg-card p-4 shadow-island text-foreground animate-in fade-in-0 zoom-in-95"
        >
          <div className="flex items-baseline justify-between gap-3 mb-2">
            <p className="text-sm font-semibold">
              {articleLabel(articleId).replace(/, art\. \d+$/, "")}, article {article.number}
            </p>
            <span className="text-[11px] text-muted-foreground shrink-0">Journal officiel</span>
          </div>
          {article.law_title && (
            <p className="text-xs text-muted-foreground mb-2 line-clamp-2 text-pretty">{article.law_title}</p>
          )}
          <p dir="auto" className="text-[13px] leading-relaxed text-foreground/90 whitespace-pre-line max-h-72 overflow-hidden text-pretty">
            <Highlighted text={article.text} quote={quote} />
          </p>
          {article.note && (
            <p lang="fr" className="mt-2 text-xs text-amber-700 text-pretty">
              {article.note}
            </p>
          )}
        </TooltipPrimitive.Content>
      </TooltipPrimitive.Portal>
    </TooltipPrimitive.Root>
  );
}

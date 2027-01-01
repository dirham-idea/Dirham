import type { ReactNode } from "react";
import { motion } from "motion/react";
import type { ArticleText } from "@/actions/drafting";
import type { LawSliceArticle } from "@/actions/contracts";
import { cn } from "@/lib/utils";

// The contract as a sheet of paper, the same on every screen that shows one:
// drafting from a template, reviewing it, editing it. The text is on the
// left; what the checks say about a clause sits in its margin, on its line.

export function ContractPaper({
  title,
  titleAr,
  meta,
  children,
  footer = "Outil documentaire, pas un avis juridique. Faites valider le contrat par un avocat avant signature.",
  className,
}: {
  title: string;
  titleAr?: string | null;
  meta?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  className?: string;
}) {
  return (
    <article className={cn("px-6 pt-10 pb-8 sm:px-10 sm:pt-12", className)}>
      <header className="text-center flex flex-col items-center gap-1.5 mb-10">
        <h2 className="font-title text-2xl font-bold tracking-wide uppercase text-balance" dir="auto">
          {title}
        </h2>
        {titleAr && (
          <p dir="rtl" lang="ar" className="text-sm text-muted-foreground">
            {titleAr}
          </p>
        )}
        {meta && <div className="text-xs text-muted-foreground tabular-nums">{meta}</div>}
      </header>
      <div className="flex flex-col">{children}</div>
      {footer && (
        <footer className="mt-8 pt-4 border-t text-[11px] text-muted-foreground leading-snug">{footer}</footer>
      )}
    </article>
  );
}

/** One clause: its text, and its margin. `rule` colors the clause's edge when
 * a check flagged it; `onSelect` makes the whole row a button. */
export function PaperClause({
  id,
  heading,
  children,
  margin,
  rule,
  active,
  onSelect,
  layoutKey,
}: {
  id?: string;
  heading?: ReactNode;
  children: ReactNode;
  margin?: ReactNode;
  rule?: string;
  active?: boolean;
  onSelect?: () => void;
  layoutKey?: string;
}) {
  return (
    <motion.section
      layout={layoutKey ? "position" : undefined}
      id={id}
      className="grid grid-cols-1 md:grid-cols-[minmax(0,1fr)_15rem] gap-x-8 gap-y-3 py-4 border-t first:border-t-0 border-border/70 scroll-mt-24"
    >
      <div
        role={onSelect ? "button" : undefined}
        tabIndex={onSelect ? 0 : undefined}
        onClick={onSelect}
        onKeyDown={onSelect ? (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), onSelect()) : undefined}
        className={cn(
          "flex flex-col gap-1.5 min-w-0 -mx-3 px-3 py-1 rounded-lg border-s-[3px] border-s-transparent transition-colors",
          rule,
          onSelect && "cursor-pointer hover:bg-muted/40 focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-primary/30",
          active && "bg-primary/5 hover:bg-primary/5",
        )}
      >
        {heading && (
          <h3 className="text-sm font-semibold tracking-tight" dir="auto">
            {heading}
          </h3>
        )}
        {children}
      </div>
      <aside className="flex flex-col gap-3 md:border-l md:border-dashed md:pl-5 min-h-6">{margin}</aside>
    </motion.section>
  );
}

// A value a document still needs ("[à compléter : Ville]") shows as the
// drafting page shows an empty field: a dashed blank to fill.
const BLANK = /(\[à compléter : [^\]]+\])/g;

/** The clause body in the paper's type. */
export function PaperText({ children, className }: { children: ReactNode; className?: string }) {
  const body =
    typeof children === "string"
      ? children.split(BLANK).map((part, i) =>
          i % 2 ? (
            <span
              key={i}
              className="px-1.5 py-0.5 rounded-md text-xs font-medium font-sans border border-dashed border-muted-foreground/40 text-muted-foreground bg-muted/50 align-[1px] box-decoration-clone"
            >
              {part.slice(15, -1)}
            </span>
          ) : (
            part
          ),
        )
      : children;
  return (
    <p className={cn("text-[15px] leading-7 text-pretty text-foreground/90 whitespace-pre-line", className)} dir="auto">
      {body}
    </p>
  );
}

/** The contract's law slice in the shape the law chips read. */
export function articleTexts(articles: LawSliceArticle[] | undefined): Record<string, ArticleText> {
  return Object.fromEntries(
    (articles ?? []).map((a) => [
      a.article_id,
      { article_id: a.article_id, law_title: a.law_title, number: a.number ?? 0, text: a.text_fr ?? a.text_ar ?? "" },
    ]),
  );
}

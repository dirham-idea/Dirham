import { AnimatePresence, motion } from "motion/react";
import {
  CheckCircleIcon,
  CircleDashedIcon,
  WarningCircleIcon,
  WarningIcon,
} from "@phosphor-icons/react";
import type {
  ContractTemplateSummary,
  DraftChecklistItem,
  DraftFinding,
  DraftPreview,
  DraftedClause,
} from "@/actions/drafting";
import { cn } from "@/lib/utils";
import { LawChip } from "./law-chip";

type Note =
  | { kind: "finding"; finding: DraftFinding }
  | { kind: "item"; item: DraftChecklistItem };

function elementOf(findingId: string, templateId: string): string | null {
  const prefix = `CHK-${templateId}-`;
  return findingId.startsWith(prefix) ? findingId.slice(prefix.length) : null;
}

/** Which notes sit in the margin of each clause: the findings on it, and the
 * state of each mandatory mention it carries. A finding on a mention whose
 * clause was dropped sits on that dropped clause. */
function notesByClause(template: ContractTemplateSummary, preview: DraftPreview) {
  const notes = new Map<DraftedClause, Note[]>();
  const push = (c: DraftedClause | undefined, n: Note) => {
    if (!c) return;
    notes.set(c, [...(notes.get(c) ?? []), n]);
  };
  const byId = new Map(preview.clauses.filter((c) => c.clause_id).map((c) => [c.clause_id!, c]));
  const flagged = new Set<string>();
  for (const f of preview.findings) {
    const el = elementOf(f.finding_id, template.template_id);
    if (el) flagged.add(el);
    const home = el ? preview.clauses.find((c) => c.elements.includes(el)) : undefined;
    push(home ?? byId.get(f.affected_clauses[0]?.clause_id), { kind: "finding", finding: f });
  }
  for (const item of preview.checklist.items) {
    if (flagged.has(item.element_id)) continue;
    push(
      preview.clauses.find((c) => c.elements.includes(item.element_id)),
      { kind: "item", item },
    );
  }
  return notes;
}

function MarginNote({ note, template }: { note: Note; template: ContractTemplateSummary }) {
  if (note.kind === "item") {
    const { item } = note;
    const done = item.status === "present";
    return (
      <div className="flex gap-2 text-xs">
        {done ? (
          <CheckCircleIcon weight="fill" className="size-4 shrink-0 text-green-700" />
        ) : (
          <CircleDashedIcon className="size-4 shrink-0 text-muted-foreground" />
        )}
        <div className="flex flex-col gap-1 min-w-0">
          <span className={cn("font-medium leading-4", done ? "text-green-700" : "text-muted-foreground")}>
            {done ? "Mention obligatoire présente" : "Mention obligatoire à compléter"}
          </span>
          <span className="text-muted-foreground leading-4">{item.label}</span>
          <LawChip
            articleId={item.article_id}
            quote={item.quote}
            articles={template.articles}
            tone={done ? "success" : "neutral"}
            className="self-start"
          />
        </div>
      </div>
    );
  }
  const { finding } = note;
  const serious = finding.severity === "critical" || finding.severity === "high";
  const Icon = serious ? WarningCircleIcon : WarningIcon;
  return (
    <div
      data-finding={finding.finding_id}
      className={cn(
        "rounded-lg p-3 flex flex-col gap-1.5 text-xs scroll-mt-4",
        serious ? "bg-red-500/10" : "bg-amber-500/10",
      )}
    >
      <div className={cn("flex gap-1.5 font-semibold leading-4", serious ? "text-red-700" : "text-amber-700")}>
        <Icon weight="fill" className="size-4 shrink-0" />
        <span className="text-pretty">{finding.title}</span>
      </div>
      {finding.business_consequence && (
        <p className="text-foreground/80 leading-relaxed text-pretty">{finding.business_consequence}</p>
      )}
      <div className="flex flex-wrap gap-1">
        {finding.law_references.map((r) => (
          <LawChip
            key={r.article_id}
            articleId={r.article_id}
            quote={r.quote}
            articles={template.articles}
            tone="danger"
          />
        ))}
      </div>
    </div>
  );
}

function ClauseText({
  clause,
  template,
  activeField,
  warned,
  onFieldClick,
}: {
  clause: DraftedClause;
  template: ContractTemplateSummary;
  activeField: string | null;
  warned: Set<string>;
  onFieldClick: (key: string) => void;
}) {
  return (
    <p className="text-[15px] leading-7 text-pretty text-foreground/90">
      {clause.segments.map((s, i) => {
        if ("text" in s) return <span key={i}>{s.text}</span>;
        const label = template.fields.find((f) => f.key === s.field)?.label_fr ?? s.field;
        const active = activeField === s.field;
        const bad = warned.has(s.field);
        return (
          <span
            key={i}
            data-field={s.field}
            role="button"
            tabIndex={-1}
            onClick={() => onFieldClick(s.field)}
            className={cn(
              "cursor-pointer rounded-md transition-[background-color,box-shadow] duration-300 box-decoration-clone",
              s.value
                ? "px-0.5 underline decoration-2 underline-offset-4"
                : "px-1.5 py-0.5 text-xs font-medium border border-dashed align-[1px]",
              s.value && !bad && "bg-primary/10 decoration-primary/40 text-foreground",
              s.value && bad && "bg-red-500/10 decoration-red-500/70 text-red-800",
              !s.value && "border-muted-foreground/40 text-muted-foreground bg-muted/50",
              active && "ring-2 ring-primary/50 bg-primary/20",
            )}
          >
            {s.value ?? label}
          </span>
        );
      })}
    </p>
  );
}

export function DraftDocument({
  template,
  preview,
  activeField,
  onFieldClick,
}: {
  template: ContractTemplateSummary;
  preview: DraftPreview | undefined;
  activeField: string | null;
  onFieldClick: (key: string) => void;
}) {
  if (!preview) {
    return (
      <div className="flex flex-col gap-4 p-10">
        {Array.from({ length: 6 }).map((_, i) => (
          <div key={i} className="h-16 rounded-lg bg-muted animate-pulse" />
        ))}
      </div>
    );
  }
  const notes = notesByClause(template, preview);
  const warned = new Set(preview.warnings.map((w) => w.key));

  return (
    <article className="px-10 pt-12 pb-10">
      <header className="text-center flex flex-col items-center gap-1.5 mb-10">
        <h2 className="font-title text-2xl font-bold tracking-wide uppercase text-balance">{template.title}</h2>
        {template.title_ar && (
          <p dir="rtl" lang="ar" className="text-sm text-muted-foreground">
            {template.title_ar}
          </p>
        )}
      </header>

      <div className="flex flex-col">
        {preview.clauses.map((c) => {
          const clauseNotes = notes.get(c) ?? [];
          return (
            <motion.section
              layout="position"
              key={c.template_clause}
              className="grid grid-cols-[minmax(0,1fr)_15rem] gap-8 py-4 border-t first:border-t-0 border-border/70"
            >
              <div className="flex flex-col gap-1.5 min-w-0">
                {c.omitted ? (
                  <div className="rounded-lg border border-dashed border-red-500/40 bg-red-500/5 px-4 py-3">
                    <p className="text-sm font-semibold text-red-700">Clause absente — {c.heading}</p>
                    <p className="text-xs text-muted-foreground mt-0.5">
                      Ses champs sont vides : elle ne figurera pas dans le contrat.
                    </p>
                  </div>
                ) : (
                  <>
                    <h3 className="text-sm font-semibold tracking-tight">{c.heading}</h3>
                    <ClauseText
                      clause={c}
                      template={template}
                      activeField={activeField}
                      warned={warned}
                      onFieldClick={onFieldClick}
                    />
                  </>
                )}
              </div>
              <aside className="flex flex-col gap-3 border-l border-dashed pl-5 min-h-6">
                <AnimatePresence initial={false} mode="popLayout">
                  {clauseNotes.map((n) => (
                    <motion.div
                      key={n.kind === "finding" ? n.finding.finding_id : `${n.item.element_id}-${n.item.status}`}
                      initial={{ opacity: 0, x: 12 }}
                      animate={{ opacity: 1, x: 0 }}
                      exit={{ opacity: 0, x: 12 }}
                      transition={{ type: "spring", stiffness: 400, damping: 30 }}
                    >
                      <MarginNote note={n} template={template} />
                    </motion.div>
                  ))}
                </AnimatePresence>
                {clauseNotes.length === 0 && c.articles.length > 0 && (
                  <div className="flex flex-wrap gap-1">
                    {c.articles.map((a) => (
                      <LawChip key={a.article_id} articleId={a.article_id} articles={template.articles} />
                    ))}
                  </div>
                )}
              </aside>
            </motion.section>
          );
        })}
      </div>

      <footer className="mt-8 pt-4 border-t text-[11px] text-muted-foreground leading-snug">
        Outil documentaire, pas un avis juridique. Faites valider le contrat par un avocat avant signature.
      </footer>
    </article>
  );
}

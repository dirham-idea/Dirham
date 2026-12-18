import { AnimatePresence, motion } from "motion/react";
import { CaretDownIcon, CheckIcon, WarningCircleIcon } from "@phosphor-icons/react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type {
  ContractTemplateSummary,
  DraftFieldError,
  DraftPreview,
  DraftValues,
  DraftWarning,
  TemplateField,
} from "@/actions/drafting";
import { cn } from "@/lib/utils";
import { LawChip } from "./law-chip";

export interface FormSection {
  id: string;
  title: string;
  number: number;
  fields: TemplateField[];
}

/** One section per clause, holding the fields that clause is the first to
 * use: the form reads in the same order as the contract it writes. */
export function formSections(template: ContractTemplateSummary): FormSection[] {
  const placed = new Set<string>();
  const sections: FormSection[] = [];
  template.clauses.forEach((c, i) => {
    const keys = c.fields.filter((k) => !placed.has(k));
    keys.forEach((k) => placed.add(k));
    const fields = template.fields.filter((f) => keys.includes(f.key));
    if (fields.length) sections.push({ id: c.id, title: c.heading, number: i + 1, fields });
  });
  return sections;
}

export const isFilled = (v: unknown) => v !== undefined && v !== null && String(v).trim() !== "";

/** Prefilled company values stay folded until asked for, so the form shows
 * what changes from one contract to the next. */
export function isFolded(f: TemplateField, values: DraftValues, flagged: Set<string>) {
  return f.default != null && String(values[f.key] ?? "") === String(f.default) && !flagged.has(f.key);
}

function FieldInput({
  field,
  value,
  invalid,
  onChange,
  onFocus,
}: {
  field: TemplateField;
  value: string;
  invalid: boolean;
  onChange: (v: string) => void;
  onFocus: () => void;
}) {
  const common = { id: `field-${field.key}`, onFocus, "aria-invalid": invalid || undefined };
  if (field.type === "select") {
    return (
      <Select value={value} onValueChange={onChange}>
        <SelectTrigger {...common} className="w-full">
          <SelectValue placeholder="Choisir" />
        </SelectTrigger>
        <SelectContent>
          {field.options.map((o) => (
            <SelectItem key={o} value={o}>
              {o}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    );
  }
  if (field.type === "textarea") {
    return (
      <Textarea
        {...common}
        rows={3}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="bg-card text-sm leading-relaxed"
      />
    );
  }
  return (
    <Input
      {...common}
      type={field.type === "date" ? "date" : field.type === "number" ? "number" : "text"}
      inputMode={field.type === "number" ? "decimal" : undefined}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="bg-card"
    />
  );
}

function FieldRow({
  field,
  template,
  value,
  active,
  warnings,
  error,
  onChange,
  onFocus,
}: {
  field: TemplateField;
  template: ContractTemplateSummary;
  value: string;
  active: boolean;
  warnings: DraftWarning[];
  error?: DraftFieldError;
  onChange: (v: string) => void;
  onFocus: () => void;
}) {
  return (
    <div
      data-field-row={field.key}
      className={cn(
        "flex flex-col gap-1.5 rounded-xl -mx-2 px-2 py-2 transition-colors duration-300",
        active && "bg-primary/5",
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <Label htmlFor={`field-${field.key}`} className="block text-foreground/80 leading-5 pt-0.5">
          {field.label_fr}
          {!field.required && <span className="font-normal text-muted-foreground"> · facultatif</span>}
        </Label>
        {field.articles.length > 0 && (
          <div className="flex flex-wrap justify-end gap-1 shrink-0">
            {field.articles.map((a) => (
              <LawChip
                key={a.article_id}
                articleId={a.article_id}
                quote={a.quote}
                articles={template.articles}
                tone={warnings.some((w) => w.article_id === a.article_id) ? "danger" : "neutral"}
              />
            ))}
          </div>
        )}
      </div>
      <FieldInput field={field} value={value} invalid={warnings.length > 0 || !!error} onChange={onChange} onFocus={onFocus} />
      {field.hint_fr && warnings.length === 0 && !error && (
        <p className="text-xs text-muted-foreground leading-snug text-pretty">{field.hint_fr}</p>
      )}
      {error && (
        <p className="text-xs text-red-700 flex gap-1.5">
          <WarningCircleIcon className="size-4 shrink-0" /> {error.message}
        </p>
      )}
      <AnimatePresence initial={false}>
        {warnings.map((w) => (
          <motion.div
            key={w.finding_id}
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }}
            className="overflow-hidden"
          >
            <div className="rounded-lg bg-red-500/10 px-3 py-2 text-xs flex flex-col gap-1">
              <p className="font-semibold text-red-700 flex gap-1.5">
                <WarningCircleIcon weight="fill" className="size-4 shrink-0" />
                <span className="text-pretty">{w.title}</span>
              </p>
              <p className="text-foreground/80 leading-relaxed text-pretty">{w.message}</p>
            </div>
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  );
}

export function DraftForm({
  template,
  sections,
  values,
  preview,
  activeField,
  openSections,
  onToggleSection,
  onChange,
  onFocusField,
}: {
  template: ContractTemplateSummary;
  sections: FormSection[];
  values: DraftValues;
  preview: DraftPreview | undefined;
  activeField: string | null;
  openSections: Set<string>;
  onToggleSection: (id: string) => void;
  onChange: (key: string, v: string) => void;
  onFocusField: (key: string) => void;
}) {
  const warningsByKey = new Map<string, DraftWarning[]>();
  for (const w of preview?.warnings ?? []) warningsByKey.set(w.key, [...(warningsByKey.get(w.key) ?? []), w]);
  const errorsByKey = new Map((preview?.errors ?? []).map((e) => [e.key, e]));
  const flagged = new Set([...warningsByKey.keys(), ...errorsByKey.keys()]);

  return (
    <div className="flex flex-col">
      {sections.map((s) => {
        const folded = s.fields.filter((f) => isFolded(f, values, flagged) && f.key !== activeField);
        const shown = openSections.has(s.id) ? s.fields : s.fields.filter((f) => !folded.includes(f));
        const done = s.fields.every((f) => !f.required || isFilled(values[f.key]));
        const issues = s.fields.reduce((n, f) => n + (warningsByKey.get(f.key)?.length ?? 0), 0);
        return (
          <section key={s.id} className="flex gap-3 py-4 border-t first:border-t-0 first:pt-0">
            <div className="flex flex-col items-center pt-0.5">
              <span
                className={cn(
                  "size-6 rounded-full grid place-items-center text-[11px] font-semibold tabular-nums transition-colors duration-300",
                  issues
                    ? "bg-red-500/10 text-red-700"
                    : done
                      ? "bg-green-500/10 text-green-700"
                      : "bg-muted text-muted-foreground",
                )}
              >
                {issues ? "!" : done ? <CheckIcon weight="bold" className="size-3.5" /> : s.number}
              </span>
            </div>
            <div className="flex-1 min-w-0 flex flex-col gap-1">
              <h3 className="text-sm font-semibold leading-6">{s.title}</h3>
              {shown.map((f) => (
                <FieldRow
                  key={f.key}
                  field={f}
                  template={template}
                  value={String(values[f.key] ?? "")}
                  active={activeField === f.key}
                  warnings={warningsByKey.get(f.key) ?? []}
                  error={errorsByKey.get(f.key)}
                  onChange={(v) => onChange(f.key, v)}
                  onFocus={() => onFocusField(f.key)}
                />
              ))}
              {folded.length > 0 && (
                <button
                  type="button"
                  onClick={() => onToggleSection(s.id)}
                  className="group flex items-center gap-2 rounded-full self-start -ml-1 px-2 py-1 text-xs text-muted-foreground hover:bg-accent transition-colors"
                >
                  <CaretDownIcon
                    className={cn("size-3.5 transition-transform", openSections.has(s.id) && "rotate-180")}
                  />
                  {openSections.has(s.id) ? (
                    "Replier les valeurs pré-remplies"
                  ) : (
                    <span className="truncate max-w-[18rem]">
                      Pré-rempli : {folded.map((f) => String(values[f.key])).join(" · ")}
                    </span>
                  )}
                </button>
              )}
            </div>
          </section>
        );
      })}
    </div>
  );
}

import { Link, createFileRoute, useNavigate } from "@tanstack/react-router";
import { useEffect, useMemo, useState } from "react";
import {
  ArrowLeftIcon,
  ArrowSquareOutIcon,
  CaretDownIcon,
  CheckCircleIcon,
  PencilSimpleIcon,
  SparkleIcon,
  WarningIcon,
  XIcon,
} from "@phosphor-icons/react";
import { format, parseISO } from "date-fns";
import { fr } from "date-fns/locale";
import {
  useAnalyzeCase,
  useCase,
  useCaseCatalog,
  useCasePreview,
  useOpenCase,
  useUpdateCase,
} from "@/actions/hooks/use-legal-cases";
import type { CaseField, CaseType, LegalCase } from "@/actions/legal-cases";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { HighlightedNotes } from "@/components/lawyer/highlighted-notes";
import { KIND_STYLE } from "@/components/lawyer/kinds";
import { CaseStatusPill } from "@/components/lawyer/case-status";
import { cn } from "@/lib/utils";

type Step = "notes" | "facts" | "documents";
const STEPS: { id: Step; label: string }[] = [
  { id: "notes", label: "Notes" },
  { id: "facts", label: "Faits" },
  { id: "documents", label: "Documents" },
];

export const Route = createFileRoute("/lawyer/cases/$id")({
  validateSearch: (s: Record<string, unknown>): { step?: Step } =>
    STEPS.some((x) => x.id === s.step) ? { step: s.step as Step } : {},
  component: CasePage,
});

function CasePage() {
  const { id } = Route.useParams();
  const { step = "notes" } = Route.useSearch();
  const navigate = useNavigate({ from: Route.fullPath });
  const query = useCase(id);
  const catalog = useCaseCatalog();

  if (query.isPending || catalog.isPending) {
    return <div className="mt-4 h-64 animate-pulse rounded-2xl bg-card" aria-busy />;
  }
  if (query.isError || catalog.isError) {
    return (
      <div className="mt-4 rounded-2xl bg-card p-4 text-sm">
        <p>Le dossier n'a pas pu être chargé.</p>
        <Button variant="outline" size="sm" className="mt-3" onClick={() => (query.refetch(), catalog.refetch())}>
          Réessayer
        </Button>
      </div>
    );
  }
  const c = query.data;
  const types = catalog.data.case_types;
  const caseType = types.find((t) => t.slug === c.case_type) ?? null;
  const go = (s: Step) => navigate({ search: { step: s }, replace: true });

  return (
    <div className="flex flex-col gap-4 pt-1">
      <div className="flex items-start gap-2">
        <Button asChild variant="ghost" size="icon" className="-ms-2 shrink-0">
          <Link to="/lawyer" aria-label="Retour aux dossiers">
            <ArrowLeftIcon className="size-5" />
          </Link>
        </Button>
        <div className="min-w-0 flex-1">
          <h1 dir="auto" className="truncate font-title text-xl font-bold">{c.client_name}</h1>
          <div className="mt-1 flex items-center gap-2 text-sm text-muted-foreground">
            <CaseStatusPill c={c} />
            <span className="truncate">{caseType?.label ?? "Type à choisir"}</span>
          </div>
        </div>
      </div>

      <div role="tablist" aria-label="Étapes" className="grid grid-cols-3 rounded-full bg-card p-1">
        {STEPS.map((s, i) => (
          <button
            key={s.id}
            role="tab"
            aria-selected={step === s.id}
            onClick={() => go(s.id)}
            className={cn(
              "rounded-full py-2 text-sm font-medium outline-none transition-colors focus-visible:ring-[3px] focus-visible:ring-ring/50",
              step === s.id ? "bg-secondary text-secondary-foreground" : "text-muted-foreground",
            )}
          >
            <span className="tabular-nums">{i + 1}.</span> {s.label}
          </button>
        ))}
      </div>

      {step === "notes" && <NotesStep c={c} types={types} onNext={() => go("facts")} />}
      {step === "facts" && <FactsStep c={c} types={types} caseType={caseType} onNext={() => go("documents")} />}
      {step === "documents" && <DocumentsStep c={c} onBack={() => go("facts")} />}
    </div>
  );
}

// ------------------------------------------------------------------ notes

function NotesStep({ c, types, onNext }: { c: LegalCase; types: CaseType[]; onNext: () => void }) {
  const analyze = useAnalyzeCase(c.id);
  const update = useUpdateCase(c.id);
  const [selected, setSelected] = useState<number | null>(null);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(c.intake_text);
  const opened = c.status === "opened";
  const running = c.analysis.status === "running";
  const fieldLabel = useMemo(() => {
    const m = new Map<string, string>();
    for (const t of types) for (const f of t.fields) m.set(f.key, f.label);
    return m;
  }, [types]);

  useEffect(() => setSelected(null), [c.highlights.length]);

  const counts = useMemo(() => {
    const m = new Map<string, number>();
    for (const h of c.highlights) m.set(h.kind, (m.get(h.kind) ?? 0) + 1);
    return [...m.entries()];
  }, [c.highlights]);

  if (editing) {
    return (
      <section className="flex flex-col gap-3">
        <textarea
          dir="auto"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          aria-label="Notes de l'entretien"
          className="min-h-[45dvh] w-full rounded-2xl border border-input bg-card px-4 py-3 text-base leading-7 outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50"
        />
        {c.highlights.length > 0 && draft !== c.intake_text && (
          <p className="text-xs text-muted-foreground">Modifier les notes retire les surlignages : relancez la lecture ensuite.</p>
        )}
        <div className="grid grid-cols-2 gap-2">
          <Button variant="outline" className="h-11" onClick={() => (setDraft(c.intake_text), setEditing(false))}>
            Annuler
          </Button>
          <Button
            className="h-11"
            disabled={update.isPending || draft === c.intake_text}
            onClick={() => update.mutate({ intake_text: draft }, { onSuccess: () => setEditing(false) })}
          >
            Enregistrer
          </Button>
        </div>
      </section>
    );
  }

  const h = selected !== null ? c.highlights[selected] : null;

  return (
    <section className="flex flex-col gap-3">
      <AnalysisBanner c={c} types={types} onAnalyze={() => analyze.mutate()} pending={analyze.isPending} />

      {counts.length > 0 && (
        <ul aria-label="Légende" className="flex flex-wrap gap-1.5">
          {counts.map(([kind, n]) => (
            <li key={kind} className={cn("rounded-full px-2.5 py-1 text-xs font-medium", KIND_STYLE[kind as keyof typeof KIND_STYLE].tint)}>
              {KIND_STYLE[kind as keyof typeof KIND_STYLE].label} <span className="tabular-nums">{n}</span>
            </li>
          ))}
        </ul>
      )}

      <div className={cn("relative rounded-2xl bg-card py-4 ps-4 pe-11", running && "opacity-60")}>
        {c.intake_text.trim() ? (
          <HighlightedNotes text={c.intake_text} highlights={c.highlights} selected={selected} onSelect={setSelected} />
        ) : (
          <p className="text-sm text-muted-foreground">Aucune note pour l'instant.</p>
        )}
        {!opened && (
          <Button
            variant="ghost"
            size="icon-sm"
            className="absolute end-2 top-2"
            aria-label="Modifier les notes"
            disabled={running}
            onClick={() => (setDraft(c.intake_text), setEditing(true))}
          >
            <PencilSimpleIcon className="size-4" />
          </Button>
        )}
      </div>

      {h && (
        <div role="region" aria-label="Point sélectionné" className="sticky bottom-[calc(env(safe-area-inset-bottom)+96px)] rounded-2xl bg-card p-4 shadow-lg shadow-black/10">
          <div className="flex items-start gap-2">
            <span className={cn("rounded-full px-2.5 py-1 text-xs font-medium", KIND_STYLE[h.kind].tint)}>{KIND_STYLE[h.kind].label}</span>
            <div className="min-w-0 flex-1">
              <p dir="auto" className="font-semibold">{h.value}</p>
              <p className="text-sm text-muted-foreground">
                {h.field ? `Remplit « ${fieldLabel.get(h.field) ?? h.field} »` : "À garder en tête"}
              </p>
            </div>
            <Button variant="ghost" size="icon-sm" aria-label="Fermer" onClick={() => setSelected(null)}>
              <XIcon className="size-4" />
            </Button>
          </div>
          {!opened && (
            <Button
              variant="outline"
              size="sm"
              className="mt-3"
              disabled={update.isPending}
              onClick={() => update.mutate({ highlights: c.highlights.filter((_, i) => i !== selected) })}
            >
              Retirer ce surlignage
            </Button>
          )}
        </div>
      )}

      <Button className="h-12 text-base" variant={c.highlights.length ? "default" : "outline"} onClick={onNext}>
        Vérifier les faits
      </Button>
    </section>
  );
}

function AnalysisBanner({
  c,
  types,
  onAnalyze,
  pending,
}: {
  c: LegalCase;
  types: CaseType[];
  onAnalyze: () => void;
  pending: boolean;
}) {
  const a = c.analysis;
  if (c.status === "opened") return null;
  if (a.status === "running") {
    return (
      <div role="status" className="flex items-center gap-3 rounded-2xl bg-blue-500/10 p-4 text-sm text-blue-700">
        <span className="size-2.5 animate-pulse rounded-full bg-blue-700" aria-hidden />
        Lecture des notes en cours…
      </div>
    );
  }
  if (a.status === "failed") {
    return (
      <div role="alert" className="flex flex-col gap-2 rounded-2xl bg-orange-500/10 p-4 text-sm text-orange-700">
        <p className="flex items-center gap-2 font-medium">
          <WarningIcon className="size-4" /> La lecture a échoué. Rien n'a été surligné.
        </p>
        {a.error && <p className="text-orange-700/90">{a.error}</p>}
        <Button size="sm" variant="outline" className="self-start" disabled={pending} onClick={onAnalyze}>
          Relancer
        </Button>
      </div>
    );
  }
  if (a.status === "done") {
    const suggested = types.find((t) => t.slug === a.suggested_case_type);
    return (
      <div role="status" className="flex flex-col gap-1 rounded-2xl bg-card p-4 text-sm">
        <p className="flex items-center gap-2 font-medium">
          <CheckCircleIcon weight="fill" className="size-4 text-green-700" />
          <span>
            <span className="tabular-nums">{c.highlights.length}</span> points relevés dans vos notes
          </span>
        </p>
        {suggested && <p className="text-muted-foreground">Affaire proposée : {suggested.label}</p>}
        {a.dropped > 0 && (
          <p className="text-muted-foreground">
            <span className="tabular-nums">{a.dropped}</span> point(s) écarté(s) : leurs mots ne figurent pas dans les notes.
          </p>
        )}
      </div>
    );
  }
  const empty = !c.intake_text.trim();
  return (
    <div className="flex flex-col gap-2 rounded-2xl bg-card p-4 text-sm">
      <p className="text-muted-foreground">Repérez les parties, dates, montants et demandes dans les notes.</p>
      <Tooltip open={empty ? undefined : false}>
        <TooltipTrigger asChild>
          <span className="self-start" tabIndex={empty ? 0 : -1}>
            <Button size="sm" disabled={empty || pending} onClick={onAnalyze}>
              <SparkleIcon weight="fill" /> Surligner les points importants
            </Button>
          </span>
        </TooltipTrigger>
        <TooltipContent>Les notes sont vides</TooltipContent>
      </Tooltip>
    </div>
  );
}

// ------------------------------------------------------------------ facts

function FactsStep({
  c,
  types,
  caseType,
  onNext,
}: {
  c: LegalCase;
  types: CaseType[];
  caseType: CaseType | null;
  onNext: () => void;
}) {
  const update = useUpdateCase(c.id);
  const [values, setValues] = useState<Record<string, string>>(c.fields);
  const [client, setClient] = useState(c.client_name);
  const opened = c.status === "opened";
  useEffect(() => setValues(c.fields), [c.fields]);
  useEffect(() => setClient(c.client_name), [c.client_name]);

  const fields: CaseField[] = caseType?.fields ?? types[0]?.fields.filter((f) => isCommon(f, types)) ?? [];
  const fromNotes = new Set(c.highlights.map((h) => h.field).filter(Boolean));
  const dirty = client !== c.client_name || JSON.stringify(values) !== JSON.stringify(c.fields);

  function save(next?: () => void) {
    update.mutate({ client_name: client.trim(), fields: values }, { onSuccess: () => next?.() });
  }

  return (
    <section className="flex flex-col gap-4">
      <fieldset className="flex flex-col gap-2" disabled={opened}>
        <legend className="mb-2 text-sm font-medium">Nature de l'affaire</legend>
        <div className="grid grid-cols-2 gap-2">
          {types.map((t) => (
            <button
              key={t.slug}
              type="button"
              aria-pressed={c.case_type === t.slug}
              disabled={update.isPending}
              onClick={() => update.mutate({ case_type: t.slug })}
              className={cn(
                "flex flex-col items-start rounded-2xl border bg-card p-3 text-start outline-none transition-colors focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:opacity-60",
                c.case_type === t.slug ? "border-primary" : "border-transparent",
              )}
            >
              <span className="text-sm font-semibold">{t.label}</span>
              <span dir="rtl" className="text-xs text-muted-foreground">{t.label_ar}</span>
              {c.analysis.suggested_case_type === t.slug && c.case_type !== t.slug && (
                <span className="mt-1 rounded-full bg-blue-500/10 px-2 py-0.5 text-[11px] font-medium text-blue-700">Proposé</span>
              )}
            </button>
          ))}
        </div>
        {caseType?.prerequisite && (
          <p className="rounded-2xl bg-amber-500/10 p-3 text-sm text-amber-700">
            <span className="font-medium">Avant le tribunal : </span>
            {caseType.prerequisite}
          </p>
        )}
      </fieldset>

      <fieldset className="flex flex-col gap-3 rounded-2xl bg-card p-4" disabled={opened}>
        <legend className="sr-only">Faits</legend>
        <FactInput
          label="Client"
          labelAr="الموكل"
          required
          value={client}
          fromNotes={fromNotes.has("client_name")}
          onChange={setClient}
        />
        {fields
          .filter((f) => f.key !== "client_name")
          .map((f) => (
            <FactInput
              key={f.key}
              label={f.label}
              labelAr={f.label_ar}
              required={f.required}
              multiline={f.kind === "fact" || f.kind === "claim"}
              value={values[f.key] ?? ""}
              fromNotes={fromNotes.has(f.key)}
              onChange={(v) => setValues((s) => ({ ...s, [f.key]: v }))}
            />
          ))}
        {!caseType && <p className="text-sm text-muted-foreground">Choisissez la nature de l'affaire pour voir ses faits propres.</p>}
      </fieldset>

      <div className="sticky bottom-0 -mx-4 grid grid-cols-2 gap-2 bg-background px-4 pt-3 pb-[calc(env(safe-area-inset-bottom)+92px)] shadow-[0_-12px_16px_-8px_var(--background)]">
        <Button variant="outline" className="h-11 bg-card" disabled={opened || !dirty || update.isPending} onClick={() => save()}>
          Enregistrer
        </Button>
        <Button className="h-11" disabled={update.isPending} onClick={() => (dirty && !opened ? save(onNext) : onNext())}>
          Documents
        </Button>
      </div>
    </section>
  );
}

// The common facts are the ones every case type lists first.
function isCommon(f: CaseField, types: CaseType[]) {
  return types.every((t) => t.fields.some((x) => x.key === f.key));
}

function FactInput({
  label,
  labelAr,
  value,
  onChange,
  required,
  multiline,
  fromNotes,
}: {
  label: string;
  labelAr: string;
  value: string;
  onChange: (v: string) => void;
  required?: boolean;
  multiline?: boolean;
  fromNotes?: boolean;
}) {
  const cls =
    "w-full rounded-xl border border-input bg-background/40 px-3 text-base outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:opacity-70";
  return (
    <label className="flex flex-col gap-1">
      <span className="flex items-center gap-2 text-sm font-medium">
        <span>
          {label}
          {required && <span className="text-orange-700"> *</span>}
        </span>
        <span dir="rtl" className="text-xs font-normal text-muted-foreground">{labelAr}</span>
        {fromNotes && value && (
          <span className="ms-auto rounded-full bg-blue-500/10 px-2 py-0.5 text-[11px] font-medium text-blue-700">Tiré des notes</span>
        )}
      </span>
      {multiline ? (
        <textarea dir="auto" value={value} onChange={(e) => onChange(e.target.value)} rows={3} className={cn(cls, "py-2 leading-6")} />
      ) : (
        <input dir="auto" value={value} onChange={(e) => onChange(e.target.value)} className={cn(cls, "h-11")} />
      )}
    </label>
  );
}

// ------------------------------------------------------------------ documents

function DocumentsStep({ c, onBack }: { c: LegalCase; onBack: () => void }) {
  const preview = useCasePreview(c.id, true);
  const open = useOpenCase(c.id);
  const catalog = useCaseCatalog();
  const labels = useMemo(() => {
    const m = new Map<string, string>([["case_type", "Nature de l'affaire"]]);
    for (const t of catalog.data?.case_types ?? []) for (const f of t.fields) m.set(f.key, f.label);
    return m;
  }, [catalog.data]);

  if (preview.isPending) return <div className="h-64 animate-pulse rounded-2xl bg-card" aria-busy />;
  if (preview.isError) {
    return (
      <div className="rounded-2xl bg-card p-4 text-sm">
        <p>L'aperçu n'a pas pu être préparé.</p>
        <Button variant="outline" size="sm" className="mt-3" onClick={() => preview.refetch()}>
          Réessayer
        </Button>
      </div>
    );
  }
  const p = preview.data;
  const opened = c.status === "opened";

  return (
    <section className="flex flex-col gap-4">
      {opened ? (
        <div className="flex flex-col gap-3 rounded-2xl bg-green-500/10 p-4 text-sm text-green-700">
          <p className="flex items-center gap-2 font-medium">
            <CheckCircleIcon weight="fill" className="size-5" /> Dossier ouvert : chantier et documents créés.
          </p>
          {c.project_id && (
            <Button asChild variant="outline" className="h-11 self-start bg-card text-foreground">
              <Link to="/projects/$id" params={{ id: c.project_id }}>
                Voir le chantier <ArrowSquareOutIcon />
              </Link>
            </Button>
          )}
        </div>
      ) : p.missing_required.length > 0 ? (
        <div className="flex flex-col gap-2 rounded-2xl bg-amber-500/10 p-4 text-sm text-amber-700">
          <p className="font-medium">Il manque, pour ouvrir le dossier :</p>
          <ul className="list-disc ps-5">
            {p.missing_required.map((k) => (
              <li key={k}>{labels.get(k) ?? k}</li>
            ))}
          </ul>
          <Button size="sm" variant="outline" className="self-start bg-card text-foreground" onClick={onBack}>
            Compléter les faits
          </Button>
        </div>
      ) : null}

      {p.deadlines.length > 0 && (
        <div className="flex flex-col gap-2">
          <h2 className="text-sm font-medium">Délais</h2>
          <ul className="flex flex-col gap-2">
            {p.deadlines.map((d) => (
              <li key={d.deadline_id} className="rounded-2xl bg-card p-4 text-sm">
                <div className="flex items-center gap-2">
                  <span className="flex-1 font-semibold">{d.label}</span>
                  {d.due_date ? (
                    <span
                      className={cn(
                        "rounded-full px-2.5 py-1 text-xs font-medium tabular-nums",
                        (d.days_left ?? 0) < 0
                          ? "bg-red-500/10 text-red-700"
                          : (d.days_left ?? 0) <= 15
                            ? "bg-orange-500/10 text-orange-700"
                            : "bg-gray-500/10 text-gray-700",
                      )}
                    >
                      {format(parseISO(d.due_date), "d MMM yyyy", { locale: fr })}
                      {d.days_left !== null && ` · ${d.days_left < 0 ? "dépassé" : `J-${d.days_left}`}`}
                    </span>
                  ) : (
                    <span className="text-xs text-muted-foreground">Date de départ : {labels.get(d.from_field) ?? d.from_field}</span>
                  )}
                </div>
                <p className="mt-1 text-xs text-muted-foreground">
                  {d.basis}
                  {!d.verified && <span className="ms-1 rounded-full bg-amber-500/10 px-1.5 py-0.5 font-medium text-amber-700">à vérifier</span>}
                </p>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="flex flex-col gap-2">
        <h2 className="text-sm font-medium">
          {opened ? "Documents du dossier" : "Documents préremplis"} <span className="tabular-nums text-muted-foreground">({p.documents.length})</span>
        </h2>
        {opened &&
          c.document_ids.length === p.documents.length &&
          p.documents.map((d, i) => (
            <Link
              key={d.template_id}
              to="/contracts/$id"
              params={{ id: c.document_ids[i] }}
              className="flex items-center gap-2 rounded-2xl bg-card p-4 outline-none active:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring/50"
            >
              <span className="min-w-0 flex-1 truncate font-semibold">{d.title}</span>
              <ArrowSquareOutIcon className="size-4 shrink-0 text-muted-foreground" />
            </Link>
          ))}
        {!opened && p.documents.map((d) => (
          <details key={d.template_id} className="group rounded-2xl bg-card">
            <summary className="flex cursor-pointer list-none items-center gap-2 rounded-2xl p-4 outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50">
              <div className="min-w-0 flex-1">
                <p className="font-semibold">{d.title}</p>
                <p className="text-xs text-muted-foreground">
                  {d.missing.length === 0 ? "Complet" : `${d.missing.length} élément(s) à compléter`}
                </p>
              </div>
              <CaretDownIcon className="size-4 text-muted-foreground transition-transform group-open:rotate-180" />
            </summary>
            <div className="flex flex-col gap-3 border-t border-border px-4 pb-4 pt-3 font-serif text-[15px] leading-7">
              {d.sections.map((s, i) => (
                <div key={i}>
                  <p className="font-sans text-xs font-semibold uppercase text-muted-foreground">{s.heading}</p>
                  <p dir="auto" className="whitespace-pre-wrap">
                    <MissingMarks text={s.text} />
                  </p>
                </div>
              ))}
            </div>
          </details>
        ))}
      </div>

      {!opened && (
        <div className="sticky bottom-0 -mx-4 bg-background px-4 pt-3 pb-[calc(env(safe-area-inset-bottom)+92px)] shadow-[0_-12px_16px_-8px_var(--background)]">
          <Tooltip open={p.missing_required.length ? undefined : false}>
            <TooltipTrigger asChild>
              <span className="block" tabIndex={p.missing_required.length ? 0 : -1}>
                <Button
                  className="h-12 w-full text-base"
                  disabled={p.missing_required.length > 0 || open.isPending}
                  onClick={() => open.mutate()}
                >
                  {open.isPending ? "Ouverture…" : "Ouvrir le dossier et créer le chantier"}
                </Button>
              </span>
            </TooltipTrigger>
            <TooltipContent>Complétez d'abord les faits requis</TooltipContent>
          </Tooltip>
        </div>
      )}
    </section>
  );
}

// "[à compléter : …]" markers stand out so the lawyer sees every gap.
function MissingMarks({ text }: { text: string }) {
  const parts = text.split(/(\[à compléter : [^\]]+\])/g);
  return (
    <>
      {parts.map((part, i) =>
        part.startsWith("[à compléter") ? (
          <mark key={i} className="rounded bg-amber-500/10 px-1 font-sans text-sm text-amber-700">
            {part.slice(1, -1)}
          </mark>
        ) : (
          <span key={i}>{part}</span>
        ),
      )}
    </>
  );
}

import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  ArrowRightIcon,
  CaretLeftIcon,
  CircleNotchIcon,
  ShieldCheckIcon,
  ShieldWarningIcon,
  StopIcon,
} from "@phosphor-icons/react";
import { useHeader } from "@/stores/header";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import {
  articleLabel,
  draftingActions,
  type ContractTemplateSummary,
  type DraftPreview,
  type DraftValues,
} from "@/actions/drafting";
import { extractErrorMessage, type ApiError } from "@/actions/api";
import { DraftDocument } from "@/components/drafting/draft-document";
import { DraftForm, formSections, isFilled } from "@/components/drafting/draft-form";
import { TemplateCards } from "@/components/drafting/template-cards";
import { useExamplePlayer } from "@/components/drafting/use-example-player";
import { AnalysisOverlay, type AnalysisStep } from "@/components/drafting/analysis-overlay";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/(app)/contracts/create/draft")({
  validateSearch: (search: Record<string, unknown>): { template?: string } => ({
    template: typeof search.template === "string" ? search.template : undefined,
  }),
  component: RouteComponent,
});

function RouteComponent() {
  useHeader("Rédiger un contrat");
  const { template: templateId } = Route.useSearch();
  const templates = useQuery({ queryKey: ["drafting", "templates"], queryFn: draftingActions.listTemplates });

  if (templates.isLoading) {
    return (
      <div className="grid gap-4 md:grid-cols-2">
        {[0, 1].map((i) => (
          <div key={i} className="h-48 rounded-xl bg-muted animate-pulse" />
        ))}
      </div>
    );
  }
  if (templates.isError) {
    return (
      <div className="flex flex-col items-start gap-3">
        <p className="text-sm text-destructive">Impossible de charger les modèles.</p>
        <Button variant="outline" onClick={() => templates.refetch()}>
          Réessayer
        </Button>
      </div>
    );
  }
  const list = templates.data ?? [];
  const selected = list.find((t) => t.template_id === templateId);
  if (!selected) {
    return (
      <div className="flex flex-col gap-4">
        <p className="text-sm text-muted-foreground max-w-prose text-pretty">
          Choisissez un modèle. Chaque clause obligatoire est rédigée à partir de l'article de loi qui l'exige, et
          vérifiée pendant que vous remplissez le formulaire.
        </p>
        <TemplateCards templates={list} />
      </div>
    );
  }
  return <DraftWorkspace key={selected.template_id} template={selected} />;
}

const ANALYSIS_STEP_MS = 1500;

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setV(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return v;
}

// Scrolls a container (not the page) so `el` sits a third of the way down.
function scrollWithin(container: HTMLElement | null, el: Element | null) {
  if (!container || !el) return;
  const top = el.getBoundingClientRect().top - container.getBoundingClientRect().top + container.scrollTop;
  container.scrollTo({ top: Math.max(0, top - container.clientHeight / 3), behavior: "smooth" });
}

function DraftWorkspace({ template }: { template: ContractTemplateSummary }) {
  const navigate = useNavigate();
  const sections = useMemo(() => formSections(template), [template]);
  const orderedFields = useMemo(() => sections.flatMap((s) => s.fields), [sections]);
  const defaults = useMemo<DraftValues>(
    () =>
      Object.fromEntries(
        template.fields.filter((f) => f.default != null).map((f) => [f.key, f.default as string | number]),
      ),
    [template],
  );
  const [values, setValues] = useState<DraftValues>(defaults);
  const [activeField, setActiveField] = useState<string | null>(null);
  const [openSections, setOpenSections] = useState<Set<string>>(new Set());
  const [analyse, setAnalyse] = useState(true);
  const [analysing, setAnalysing] = useState(false);
  const formRef = useRef<HTMLDivElement>(null);
  const docRef = useRef<HTMLDivElement>(null);

  const debounced = useDebounced(values, 200);
  const preview = useQuery({
    queryKey: ["drafting", "preview", template.template_id, debounced],
    queryFn: () => draftingActions.preview(template.template_id, debounced),
    placeholderData: (prev) => prev,
  });

  const focusField = useCallback(
    (key: string | null) => {
      setActiveField(key);
      if (!key) return;
      const section = sections.find((s) => s.fields.some((f) => f.key === key));
      const field = template.fields.find((f) => f.key === key);
      if (section && field?.default != null) {
        setOpenSections((prev) => (prev.has(section.id) ? prev : new Set(prev).add(section.id)));
      }
    },
    [sections, template],
  );

  // Follow the active field in both panes: its input in the form, its value
  // in the contract.
  useEffect(() => {
    if (!activeField) return;
    const id = requestAnimationFrame(() => {
      scrollWithin(formRef.current, formRef.current?.querySelector(`[data-field-row="${activeField}"]`) ?? null);
      scrollWithin(docRef.current, docRef.current?.querySelector(`[data-field="${activeField}"]`) ?? null);
    });
    return () => cancelAnimationFrame(id);
  }, [activeField]);

  const player = useExamplePlayer({ fields: orderedFields, defaults, setValues, onField: focusField });

  // When an example finishes, bring the contract's first issue into view (or
  // its top, when there is none): that is what the example is there to show.
  const wasPlaying = useRef<string | null>(null);
  useEffect(() => {
    const finished = wasPlaying.current && !player.playing;
    wasPlaying.current = player.playing;
    if (!finished) return;
    const id = setTimeout(() => {
      const first = docRef.current?.querySelector("[data-finding]") ?? null;
      if (first) scrollWithin(docRef.current, first);
      else docRef.current?.scrollTo({ top: 0, behavior: "smooth" });
      formRef.current?.scrollTo({ top: 0, behavior: "smooth" });
    }, 700);
    return () => clearTimeout(id);
  }, [player.playing]);

  const [analysisDone, setAnalysisDone] = useState(false);
  const analysisSteps = useMemo<AnalysisStep[]>(() => {
    const laws = [...new Set(template.elements.map((e) => articleLabel(e.article_id).replace(/, art\..*$/, "")))];
    const limits = template.fields.filter((f) => f.articles.length > 0 && f.type === "number").length;
    const clauses = preview.data?.clauses.filter((c) => !c.omitted).length ?? 0;
    return [
      { label: `Lecture des ${clauses} clauses`, detail: "Découpage et rattachement de chaque clause au modèle" },
      { label: "Recherche des articles applicables", detail: laws.join(" · ") },
      {
        label: `Contrôle des ${template.elements.length} mentions obligatoires`,
        detail: "Présence et précision de chaque mention exigée",
      },
      { label: "Vérification des limites légales", detail: `${limits} valeurs comparées au texte du Journal officiel` },
      { label: "Calcul du score de conformité" },
    ];
  }, [template, preview.data]);

  const create = useMutation({
    // The checks run in code at creation, in well under a second. With
    // "Analyse" on, the result is held back behind a paced walk through
    // those checks so the audience can follow them; the real AI job is not
    // queued (it takes minutes, which a demo cannot wait for).
    mutationFn: async () => {
      const started = Date.now();
      const created = await draftingActions.create(template.template_id, values, false);
      if (analyse) {
        await new Promise((r) => setTimeout(r, Math.max(0, ANALYSIS_STEP_MS * analysisSteps.length - (Date.now() - started))));
        setAnalysisDone(true);
        await new Promise((r) => setTimeout(r, 700));
      }
      return created;
    },
    onMutate: () => {
      setAnalysisDone(false);
      if (analyse) setAnalysing(true);
    },
    onSettled: () => setAnalysing(false),
    onSuccess: ({ contract_id, findings }) => {
      toast.success(
        findings
          ? `Contrat créé et vérifié : ${findings} point${findings > 1 ? "s" : ""} à corriger.`
          : "Contrat créé et vérifié : conforme au modèle.",
      );
      navigate({ to: "/contracts/$id", params: { id: contract_id } });
    },
    onError: (error) => {
      try {
        const parsed: ApiError = JSON.parse((error as Error).message);
        const errs = parsed.error?.extra_details?.errors as { message: string }[] | undefined;
        if (errs?.length) {
          toast.error(errs[0].message);
          return;
        }
      } catch {
        // fall through to the generic message
      }
      toast.error(extractErrorMessage(error));
    },
  });

  const requiredMissing = template.fields.filter((f) => f.required && !isFilled(values[f.key]));
  const blocking = (preview.data?.errors ?? []).length > 0;
  const syncing = preview.isFetching || debounced !== values;
  const canCreate = !requiredMissing.length && !blocking && !player.playing && !syncing && !create.isPending;
  const blockReason = player.playing
    ? "Attendez la fin du remplissage."
    : blocking
      ? "Corrigez les champs signalés."
      : requiredMissing.length
        ? `Encore ${requiredMissing.length} champ${requiredMissing.length > 1 ? "s" : ""} à remplir : ${requiredMissing
            .slice(0, 3)
            .map((f) => f.label_fr.toLowerCase())
            .join(", ")}${requiredMissing.length > 3 ? "…" : ""}`
        : null;

  return (
    <div className="flex flex-col gap-4 h-[calc(100dvh-8.5rem)] min-h-[34rem]">
      {/* Command bar: where you are, the law check at a glance, the examples, create. */}
      <div className="flex items-center gap-4 bg-card border rounded-xl shadow-island px-4 py-3">
        <Button variant="ghost" size="icon" asChild className="shrink-0">
          <Link to="/contracts/create/draft" search={{}} aria-label="Retour aux modèles">
            <CaretLeftIcon className="size-4" />
          </Link>
        </Button>
        <div className="min-w-0 flex-1">
          <p className="font-title text-base font-bold leading-tight truncate">{template.title}</p>
          <p className="text-xs text-muted-foreground truncate">Rédigé depuis le modèle · vérifié pendant la saisie</p>
        </div>

        <LawStatus
          preview={preview.data}
          onJump={() => scrollWithin(docRef.current, docRef.current?.querySelector("[data-finding]") ?? null)}
        />

        <div className="flex items-center gap-1.5 shrink-0 pl-4 border-l">
          <span className="text-xs text-muted-foreground mr-1">Exemples</span>
          {template.examples.map((ex) => {
            const risky = ex.id !== "conforme";
            const Icon = risky ? ShieldWarningIcon : ShieldCheckIcon;
            const isPlaying = player.playing === ex.id;
            return (
              <Tooltip key={ex.id}>
                <TooltipTrigger asChild>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => (isPlaying ? player.stop() : player.play(ex))}
                    disabled={!!player.playing && !isPlaying}
                    className="gap-1.5"
                  >
                    {isPlaying ? (
                      <StopIcon weight="fill" className="size-3.5" />
                    ) : (
                      <Icon weight="fill" className={cn("size-4", risky ? "text-red-700" : "text-green-700")} />
                    )}
                    {isPlaying ? "Arrêter" : risky ? "À risques" : "Conforme"}
                  </Button>
                </TooltipTrigger>
                {ex.description && <TooltipContent className="max-w-xs">{ex.description}</TooltipContent>}
              </Tooltip>
            );
          })}
        </div>

        <div className="flex items-center gap-3 shrink-0 pl-4 border-l">
          <Tooltip>
            <TooltipTrigger asChild>
              <label className="flex items-center gap-1.5 text-xs text-muted-foreground cursor-pointer select-none">
                <Checkbox checked={analyse} onCheckedChange={(v) => setAnalyse(v === true)} />
                Analyse IA
              </label>
            </TooltipTrigger>
            <TooltipContent className="max-w-xs">
              Montre l'analyse étape par étape à la création : lecture des clauses, articles applicables, mentions
              obligatoires, limites légales, score.
            </TooltipContent>
          </Tooltip>
          <Tooltip>
            <TooltipTrigger asChild>
              <span>
                <Button disabled={!canCreate} onClick={() => create.mutate()} className="gap-1.5">
                  {create.isPending ? (
                    <CircleNotchIcon className="size-4 animate-spin" />
                  ) : (
                    <ArrowRightIcon className="size-4" />
                  )}
                  Créer le contrat
                </Button>
              </span>
            </TooltipTrigger>
            {blockReason && <TooltipContent className="max-w-xs">{blockReason}</TooltipContent>}
          </Tooltip>
        </div>
      </div>

      <AnalysisOverlay open={analysing} steps={analysisSteps} stepMs={ANALYSIS_STEP_MS} finished={analysisDone} />

      <div className="grid grid-cols-[minmax(20rem,26rem)_minmax(0,1fr)] gap-4 flex-1 min-h-0">
        <div ref={formRef} className="bg-card border rounded-xl shadow-island p-5 overflow-y-auto overscroll-contain">
          <DraftForm
            template={template}
            sections={sections}
            values={values}
            preview={preview.data}
            activeField={activeField}
            openSections={openSections}
            onToggleSection={(id) =>
              setOpenSections((prev) => {
                const next = new Set(prev);
                if (next.has(id)) next.delete(id);
                else next.add(id);
                return next;
              })
            }
            onChange={(key, v) => setValues((prev) => ({ ...prev, [key]: v }))}
            onFocusField={setActiveField}
          />
        </div>
        <div ref={docRef} className="bg-card border rounded-xl shadow-island overflow-y-auto overscroll-contain">
          {preview.isError && !preview.data ? (
            <div className="p-10 flex flex-col items-start gap-3">
              <p className="text-sm text-destructive">Aperçu indisponible.</p>
              <Button size="sm" variant="outline" onClick={() => preview.refetch()}>
                Réessayer
              </Button>
            </div>
          ) : (
            <DraftDocument
              template={template}
              preview={preview.data}
              activeField={activeField}
              onFieldClick={(key) => {
                focusField(key);
                requestAnimationFrame(() => document.getElementById(`field-${key}`)?.focus({ preventScroll: true }));
              }}
            />
          )}
        </div>
      </div>
    </div>
  );
}

const DOT = {
  present: "bg-green-600",
  vague: "bg-red-600",
  missing: "bg-red-600",
  pending: "bg-muted-foreground/30",
} as const;

/** The law check at a glance: one dot per mandatory mention, then what needs fixing. */
function LawStatus({ preview, onJump }: { preview: DraftPreview | undefined; onJump: () => void }) {
  if (!preview) return null;
  const { items, present, total } = preview.checklist;
  const issues = preview.findings.length;
  return (
    <div className="flex items-center gap-2 shrink-0">
      <Tooltip>
        <TooltipTrigger asChild>
          <div className="flex items-center gap-2 rounded-full bg-muted/60 px-3 py-1.5">
            <div className="flex gap-1">
              {items.map((i) => (
                <span key={i.element_id} className={cn("size-2 rounded-full transition-colors duration-300", DOT[i.status])} />
              ))}
            </div>
            <span className="text-xs font-medium tabular-nums">
              {present}/{total} mentions obligatoires
            </span>
          </div>
        </TooltipTrigger>
        <TooltipContent className="max-w-xs">
          <ul className="flex flex-col gap-0.5">
            {items.map((i) => (
              <li key={i.element_id}>
                {i.status === "present" ? "✓" : i.status === "pending" ? "·" : "✗"} {i.label}
              </li>
            ))}
          </ul>
        </TooltipContent>
      </Tooltip>
      {issues > 0 ? (
        <button
          type="button"
          onClick={onJump}
          className="inline-flex items-center gap-1.5 rounded-full bg-red-500/10 text-red-700 px-3 py-1.5 text-xs font-semibold tabular-nums hover:bg-red-500/15 transition-colors"
        >
          <ShieldWarningIcon weight="fill" className="size-4" />
          {issues} point{issues > 1 ? "s" : ""} à corriger
        </button>
      ) : preview.complete ? (
        <span className="inline-flex items-center gap-1.5 rounded-full bg-green-500/10 text-green-700 px-3 py-1.5 text-xs font-semibold">
          <ShieldCheckIcon weight="fill" className="size-4" /> Conforme
        </span>
      ) : null}
    </div>
  );
}

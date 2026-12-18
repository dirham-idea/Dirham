import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { motion } from "motion/react";
import { toast } from "sonner";
import {
  ArrowLeftIcon,
  CheckCircleIcon,
  CircleIcon,
  FileTextIcon,
  ScalesIcon,
  WarningCircleIcon,
} from "@phosphor-icons/react";
import { useHeader } from "@/stores/header";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import {
  articleLabel,
  draftingActions,
  type ContractTemplateSummary,
  type DraftValues,
} from "@/actions/drafting";
import { extractErrorMessage, type ApiError } from "@/actions/api";

export const Route = createFileRoute("/(app)/contracts/create/draft")({
  validateSearch: (search: Record<string, unknown>): { template?: string } => ({
    template: typeof search.template === "string" ? search.template : undefined,
  }),
  component: RouteComponent,
});

function RouteComponent() {
  useHeader("Rédiger un contrat");
  const { template: templateId } = Route.useSearch();
  const navigate = useNavigate();
  const templates = useQuery({ queryKey: ["drafting", "templates"], queryFn: draftingActions.listTemplates });

  if (templates.isLoading) {
    return <p className="text-sm text-muted-foreground p-6">Chargement des modèles…</p>;
  }
  if (templates.isError) {
    return (
      <div className="p-6 space-y-3">
        <p className="text-sm text-destructive">Impossible de charger les modèles.</p>
        <Button variant="outline" onClick={() => templates.refetch()}>Réessayer</Button>
      </div>
    );
  }
  const list = templates.data ?? [];
  const selected = list.find((t) => t.template_id === templateId);
  if (!selected) {
    return (
      <TemplatePicker
        templates={list}
        onPick={(id) => navigate({ to: "/contracts/create/draft", search: { template: id } })}
      />
    );
  }
  return <DraftForm key={selected.template_id} template={selected} />;
}

function TemplatePicker({
  templates,
  onPick,
}: {
  templates: ContractTemplateSummary[];
  onPick: (id: string) => void;
}) {
  if (templates.length === 0) {
    return <p className="text-sm text-muted-foreground p-6">Aucun modèle disponible.</p>;
  }
  return (
    <div className="space-y-4 max-w-3xl">
      <p className="text-sm text-muted-foreground">
        Choisissez un modèle. Chaque clause obligatoire est rédigée à partir de l'article de loi qui
        l'exige.
      </p>
      <div className="grid gap-4 md:grid-cols-2">
        {templates.map((t) => (
          <button
            key={t.template_id}
            onClick={() => onPick(t.template_id)}
            className="text-left p-5 border rounded-xl shadow-island bg-card hover:border-primary/40 transition-colors"
          >
            <div className="flex items-center gap-2 font-semibold">
              <FileTextIcon className="size-5 text-primary" /> {t.title}
            </div>
            {t.description && <p className="text-sm text-muted-foreground mt-1">{t.description}</p>}
            <p className="text-xs text-muted-foreground mt-3">
              {t.elements.length} mentions obligatoires ·{" "}
              {[...new Set(t.elements.map((e) => articleLabel(e.article_id).split(",")[0]))].join(", ")}
            </p>
          </button>
        ))}
      </div>
    </div>
  );
}

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setV(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return v;
}

function DraftForm({ template }: { template: ContractTemplateSummary }) {
  const navigate = useNavigate();
  const [values, setValues] = useState<DraftValues>(() =>
    Object.fromEntries(
      template.fields.filter((f) => f.default != null).map((f) => [f.key, f.default as string | number]),
    ),
  );
  const debounced = useDebounced(values, 250);
  const preview = useQuery({
    queryKey: ["drafting", "preview", template.template_id, debounced],
    queryFn: () => draftingActions.preview(template.template_id, debounced),
    placeholderData: (prev) => prev,
  });

  const errorsByKey = useMemo(
    () => Object.fromEntries((preview.data?.errors ?? []).map((e) => [e.key, e])),
    [preview.data],
  );
  const checklist = preview.data?.checklist ?? [];
  const done = checklist.filter((i) => i.done).length;
  const blocking = (preview.data?.errors ?? []).length > 0;
  const complete = checklist.length > 0 && done === checklist.length;
  const requiredMissing = template.fields.some(
    (f) => f.required && String(values[f.key] ?? "").trim() === "",
  );

  const create = useMutation({
    mutationFn: () => draftingActions.create(template.template_id, values),
    onSuccess: ({ contract_id }) => {
      toast.success("Contrat créé. La vérification juridique est lancée.");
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

  const set = (key: string, v: string) => setValues((prev) => ({ ...prev, [key]: v }));
  const fieldsByClause = template.clauses.filter((c) => c.fields.length > 0);
  const placed = new Set<string>();

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        <Button variant="ghost" size="sm" onClick={() => navigate({ to: "/contracts/create/draft", search: {} })}>
          <ArrowLeftIcon className="size-4 mr-1" /> Modèles
        </Button>
        <h2 className="font-title font-bold text-lg">{template.title}</h2>
      </div>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)_280px]">
        {/* Form, grouped by the clause each field fills */}
        <div className="p-5 border rounded-xl shadow-island bg-card space-y-5 h-fit">
          {fieldsByClause.map((c) => {
            const keys = c.fields.filter((k) => !placed.has(k));
            keys.forEach((k) => placed.add(k));
            if (keys.length === 0) return null;
            return (
              <div key={c.id} className="space-y-3">
                <p className="text-xs font-medium text-muted-foreground uppercase tracking-wide">
                  {c.heading.replace(/^Article \d+ — /, "")}
                </p>
                {keys.map((k) => {
                  const f = template.fields.find((x) => x.key === k)!;
                  const err = errorsByKey[k];
                  return (
                    <div key={k} className="space-y-1.5">
                      <Label htmlFor={k}>
                        {f.label_fr}
                        {f.limit && (
                          <span className="ml-2 text-[10px] font-medium px-1.5 py-0.5 rounded-full bg-blue-500/10 text-blue-700">
                            {articleLabel(f.limit.article_id)}
                          </span>
                        )}
                      </Label>
                      {f.type === "select" ? (
                        <Select value={String(values[k] ?? "")} onValueChange={(v) => set(k, v)}>
                          <SelectTrigger id={k} className="w-full">
                            <SelectValue placeholder="Choisir" />
                          </SelectTrigger>
                          <SelectContent>
                            {f.options.map((o) => (
                              <SelectItem key={o} value={o}>{o}</SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                      ) : (
                        <Input
                          id={k}
                          type={f.type === "date" ? "date" : f.type === "number" ? "number" : "text"}
                          value={String(values[k] ?? "")}
                          onChange={(e) => set(k, e.target.value)}
                          aria-invalid={!!err}
                        />
                      )}
                      {err && (
                        <p className="text-xs text-red-700 flex gap-1">
                          <WarningCircleIcon className="size-3.5 shrink-0 mt-0.5" />
                          <span>
                            {err.message}
                            {err.quote && (
                              <span className="block text-muted-foreground italic">
                                « {err.quote} » ({articleLabel(err.article_id ?? "")})
                              </span>
                            )}
                          </span>
                        </p>
                      )}
                    </div>
                  );
                })}
              </div>
            );
          })}
        </div>

        {/* Live preview: the contract as it will be created */}
        <div className="p-6 border rounded-xl shadow-island bg-card space-y-4 h-fit">
          <p className="text-center font-title font-bold">{template.title.toUpperCase()}</p>
          {preview.isError && (
            <div className="text-sm text-destructive flex items-center gap-2">
              Aperçu indisponible.
              <Button size="sm" variant="outline" onClick={() => preview.refetch()}>Réessayer</Button>
            </div>
          )}
          {(preview.data?.clauses ?? []).map((c) => (
            <motion.div key={c.clause_id} layout className="space-y-1">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-sm font-semibold">{c.heading}</span>
                {c.articles.map((a) => (
                  <ArticleChip key={a.article_id} articleId={a.article_id} template={template} />
                ))}
              </div>
              <p className="text-sm leading-relaxed whitespace-pre-wrap">
                <FilledText text={c.text} template={template} />
              </p>
            </motion.div>
          ))}
        </div>

        {/* Mandatory elements: green as their fields are filled */}
        <div className="space-y-3">
          <div className="p-5 border rounded-xl shadow-island bg-card space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold flex items-center gap-2">
                <ScalesIcon className="size-4 text-muted-foreground" /> Mentions obligatoires
              </h3>
              <span className="text-xs font-medium">{done}/{checklist.length}</span>
            </div>
            <ul className="space-y-2.5">
              {checklist.map((i) => (
                <li key={i.id} className="flex gap-2 text-sm">
                  {i.done ? (
                    <CheckCircleIcon weight="fill" className="size-4 shrink-0 mt-0.5 text-green-700" />
                  ) : (
                    <CircleIcon className="size-4 shrink-0 mt-0.5 text-muted-foreground" />
                  )}
                  <span>
                    <span className={i.done ? "" : "text-muted-foreground"}>{i.label}</span>
                    <span className="block text-[11px] text-muted-foreground">{articleLabel(i.article_id)}</span>
                  </span>
                </li>
              ))}
            </ul>
          </div>
          <Tooltip>
            <TooltipTrigger asChild>
              <span className="block">
                <Button
                  className="w-full"
                  disabled={!complete || blocking || requiredMissing || create.isPending}
                  onClick={() => create.mutate()}
                >
                  {create.isPending ? "Création…" : "Créer et vérifier"}
                </Button>
              </span>
            </TooltipTrigger>
            {(!complete || blocking || requiredMissing) && (
              <TooltipContent>
                {blocking ? "Corrigez les champs signalés." : "Remplissez tous les champs obligatoires."}
              </TooltipContent>
            )}
          </Tooltip>
          <p className="text-[11px] text-muted-foreground leading-snug">
            Outil documentaire, pas un avis juridique. Faites valider le contrat par un avocat avant signature.
          </p>
        </div>
      </div>
    </div>
  );
}

function ArticleChip({ articleId, template }: { articleId: string; template: ContractTemplateSummary }) {
  const quote = template.elements.find((e) => e.article_id === articleId && e.quote)?.quote;
  const chip = (
    <span className="text-[10px] font-medium px-1.5 py-0.5 rounded-full bg-blue-500/10 text-blue-700">
      {articleLabel(articleId)}
    </span>
  );
  if (!quote) return chip;
  return (
    <Tooltip>
      <TooltipTrigger asChild>{chip}</TooltipTrigger>
      <TooltipContent className="max-w-xs">« {quote} »</TooltipContent>
    </Tooltip>
  );
}

// Unfilled fields come back as "[key]": show them as labelled blanks.
function FilledText({ text, template }: { text: string; template: ContractTemplateSummary }) {
  const parts = text.split(/(\[[a-z_]+\])/g);
  return (
    <>
      {parts.map((p, i) => {
        const m = p.match(/^\[([a-z_]+)\]$/);
        if (!m) return <span key={i}>{p}</span>;
        const label = template.fields.find((f) => f.key === m[1])?.label_fr ?? m[1];
        return (
          <span key={i} className="px-1 rounded bg-orange-500/10 text-orange-700 text-xs align-baseline">
            {label}
          </span>
        );
      })}
    </>
  );
}

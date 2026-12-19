import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import { toast } from "sonner";
import {
  ArrowLeftIcon,
  ArrowRightIcon,
  CheckCircleIcon,
  CircleNotchIcon,
  DownloadSimpleIcon,
  FileCsvIcon,
  HandshakeIcon,
  HardHatIcon,
  LinkSimpleIcon,
  PlugsConnectedIcon,
  ProhibitIcon,
  ScalesIcon,
  ShieldWarningIcon,
  SparkleIcon,
  UploadSimpleIcon,
  UserPlusIcon,
  UsersThreeIcon,
} from "@phosphor-icons/react";
import { useHeader } from "@/stores/header";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import {
  articleLabel,
  batchActions,
  draftingActions,
  type BatchResult,
  type BatchRowResult,
  type ContractTemplateSummary,
  type CrmList,
  type DraftValues,
  type SourceKind,
} from "@/actions/drafting";
import { projectActions } from "@/actions/projects";
import { extractErrorMessage } from "@/actions/api";
import { autoMap, downloadText, mapRows, parseCsv, templateCsv, type ParsedCsv } from "@/components/drafting/batch-csv";
import { cn } from "@/lib/utils";
import hubspotLogo from "@/assets/crm-logos/hubspot.svg";
import odooLogo from "@/assets/crm-logos/odoo.svg";
import zohoLogo from "@/assets/crm-logos/zoho.svg";
import pipedriveLogo from "@/assets/crm-logos/pipedrive.png";
import bitrix24Logo from "@/assets/crm-logos/bitrix24.svg";
import workableLogo from "@/assets/crm-logos/workable.svg";
import recruiteeLogo from "@/assets/crm-logos/recruitee.png";
import teamtailorLogo from "@/assets/crm-logos/teamtailor.svg";

export const Route = createFileRoute("/(app)/contracts/create/batch")({
  component: RouteComponent,
});

// Templates whose form is one row of a spreadsheet: one person or one company.
const BATCHABLE: Record<string, { icon: typeof HardHatIcon; noun: string; sample: string; sampleLabel: string }> = {
  "cdd-chantier": {
    icon: HardHatIcon,
    noun: "salariés",
    sample: "/samples/cdd-chantier-opgi-2026-14-lot3.csv",
    sampleLabel: "54 salariés du lot 3, OPGI-2026-14",
  },
  "sous-traitance-btp": {
    icon: HandshakeIcon,
    noun: "sous-traitants",
    sample: "/samples/sous-traitants-opgi-2026-14.csv",
    sampleLabel: "6 sous-traitants du marché OPGI-2026-14",
  },
};

type Source =
  | { kind: "csv"; fileName: string; csv: ParsedCsv; mapping: Record<string, number | null> }
  | { kind: "crm"; list: CrmList };

const STATUS_PILL = {
  ok: { label: "Conforme", className: "bg-green-500/10 text-green-700", icon: CheckCircleIcon },
  flagged: { label: "À risque", className: "bg-orange-500/10 text-orange-700", icon: ShieldWarningIcon },
  invalid: { label: "Bloqué", className: "bg-red-500/10 text-red-700", icon: ProhibitIcon },
} as const;

function RouteComponent() {
  useHeader("Création en lot");
  const templates = useQuery({ queryKey: ["drafting", "templates"], queryFn: draftingActions.listTemplates });
  const batchable = (templates.data ?? []).filter((t) => t.template_id in BATCHABLE);
  const [templateId, setTemplateId] = useState("cdd-chantier");
  const [source, setSource] = useState<Source | null>(null);
  const template = batchable.find((t) => t.template_id === templateId);

  if (templates.isLoading) {
    return <div className="h-96 rounded-xl bg-muted animate-pulse max-w-6xl" />;
  }
  if (templates.isError || !template) {
    return (
      <div className="flex items-center gap-3">
        <p className="text-sm text-destructive">Impossible de charger les modèles.</p>
        <Button variant="outline" size="sm" onClick={() => templates.refetch()}>
          Réessayer
        </Button>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6 max-w-6xl">
      <AnimatePresence mode="wait" initial={false}>
        {source ? (
          <motion.div
            key="review"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }}
          >
            <BatchReview template={template} source={source} onSource={setSource} onBack={() => setSource(null)} />
          </motion.div>
        ) : (
          <motion.div key="source" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <SourcePicker
              templates={batchable}
              templateId={templateId}
              onTemplate={setTemplateId}
              onSource={(s, tid) => {
                if (tid) setTemplateId(tid);
                setSource(s);
              }}
            />
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

// ============= Step 1: where the rows come from =============

function SourcePicker({
  templates,
  templateId,
  onTemplate,
  onSource,
}: {
  templates: ContractTemplateSummary[];
  templateId: string;
  onTemplate: (id: string) => void;
  onSource: (s: Source, templateId?: string) => void;
}) {
  const template = templates.find((t) => t.template_id === templateId)!;
  const meta = BATCHABLE[templateId];
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [loadingSample, setLoadingSample] = useState(false);
  const loadText = (fileName: string, text: string) => {
    const csv = parseCsv(text);
    if (!csv.headers.length || !csv.rows.length) {
      toast.error("Ce fichier ne contient aucune ligne.");
      return;
    }
    onSource({ kind: "csv", fileName, csv, mapping: autoMap(template, csv.headers) });
  };
  const readFile = async (file: File) => {
    if (!/\.(csv|txt)$/i.test(file.name)) {
      toast.error("Choisissez un fichier .csv (Excel : Enregistrer sous → CSV).");
      return;
    }
    loadText(file.name, await file.text());
  };
  const useSample = async () => {
    setLoadingSample(true);
    try {
      const res = await fetch(meta.sample);
      loadText(meta.sample.split("/").pop()!, await res.text());
    } catch {
      toast.error("Impossible de charger le fichier d'exemple.");
    } finally {
      setLoadingSample(false);
    }
  };
  return (
    <div className="flex flex-col gap-8">
      <header className="flex flex-col gap-2 max-w-3xl">
        <Link to="/contracts/create" className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground w-fit">
          <ArrowLeftIcon className="size-3" /> Nouveau contrat
        </Link>
        <h1 className="font-title text-2xl font-bold tracking-tight">Créer des dizaines de contrats en une fois</h1>
        <p className="text-sm text-muted-foreground text-pretty">
          Une ligne par salarié ou par sous-traitant. Chaque contrat est rédigé depuis le modèle de loi et vérifié par
          les mêmes règles que le formulaire : vous voyez les contrats à risque avant de créer quoi que ce soit.
        </p>
      </header>

      <div className="flex flex-col gap-3">
        <span className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Modèle</span>
        <div role="radiogroup" className="flex flex-wrap gap-2">
          {templates.map((t) => {
            const Icon = BATCHABLE[t.template_id].icon;
            const on = t.template_id === templateId;
            return (
              <button
                key={t.template_id}
                type="button"
                role="radio"
                aria-checked={on}
                onClick={() => onTemplate(t.template_id)}
                className={cn(
                  "inline-flex items-center gap-2 h-10 rounded-full border px-4 text-sm font-medium transition-colors",
                  on ? "bg-card border-primary/50 shadow-island" : "bg-background hover:bg-accent",
                )}
              >
                <Icon className="size-4" /> {t.title}
                
              </button>
            );
          })}
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        {/* CSV */}
        <section className="bg-card border rounded-xl shadow-island p-6 flex flex-col gap-5">
          <div className="flex items-start gap-3">
            <span className="size-11 shrink-0 rounded-2xl bg-primary/10 grid place-items-center">
              <FileCsvIcon className="size-6" />
            </span>
            <div className="flex flex-col gap-0.5">
              <h2 className="font-title text-lg font-bold">Importer un fichier</h2>
              <p className="text-sm text-muted-foreground">
                L'export de votre logiciel de paie ou de votre tableur, en CSV. Les colonnes sont reconnues
                automatiquement.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => inputRef.current?.click()}
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              const f = e.dataTransfer.files[0];
              if (f) void readFile(f);
            }}
            className={cn(
              "flex flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed py-10 px-6 transition-colors focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50",
              dragging ? "border-primary bg-primary/5" : "border-input hover:border-primary/40 hover:bg-muted/30",
            )}
          >
            <UploadSimpleIcon className="size-8 text-muted-foreground" />
            <span className="text-sm font-medium">Déposez le fichier ici, ou cliquez pour le choisir</span>
            <span className="text-xs text-muted-foreground">.csv · séparateur ; ou , · jusqu'à 500 lignes</span>
          </button>
          <input
            ref={inputRef}
            type="file"
            accept=".csv,text/csv"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) void readFile(f);
              e.target.value = "";
            }}
          />
          <div className="flex flex-col rounded-xl bg-muted/50 divide-y divide-border/60">
            <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
              <span className="flex flex-col">
                <span className="text-sm font-medium">Modèle à remplir</span>
                <span className="text-xs text-muted-foreground">
                  {template.fields.length} colonnes et une ligne d'exemple · Excel, Google Sheets, LibreOffice
                </span>
              </span>
              <Button
                variant="outline"
                size="sm"
                onClick={() => downloadText(`modele-${template.template_id}.csv`, templateCsv(template))}
              >
                <DownloadSimpleIcon className="size-4" /> Télécharger le modèle
              </Button>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
              <span className="flex flex-col">
                <span className="text-sm font-medium">Fichier d'exemple</span>
                <span className="text-xs text-muted-foreground">{meta.sampleLabel}</span>
              </span>
              <div className="flex items-center gap-2">
                <Button variant="ghost" size="sm" asChild>
                  <a href={meta.sample} download>
                    <DownloadSimpleIcon className="size-4" /> Télécharger
                  </a>
                </Button>
                <Button variant="outline" size="sm" onClick={useSample} disabled={loadingSample}>
                  {loadingSample ? <CircleNotchIcon className="size-4 animate-spin" /> : <SparkleIcon className="size-4" />}
                  Utiliser l'exemple
                </Button>
              </div>
            </div>
          </div>
        </section>

        <ConnectorPanel templates={templates} templateId={templateId} onSource={onSource} />
      </div>
    </div>
  );
}

// ============= CRM and recruitment tools =============

const KIND_TABS = [
  { kind: "ats", label: "Recrutement", icon: UserPlusIcon, hint: "Les candidats embauchés deviennent des CDD." },
  { kind: "crm", label: "CRM", icon: UsersThreeIcon, hint: "Les affaires signées deviennent des contrats de sous-traitance." },
] as const;

// Each tool's own mark, bundled from the vendor (Simple Icons for HubSpot,
// Odoo and Zoho; the vendor's site icon for the rest). A tool without one
// falls back to its initials rather than a made-up logo.
const TOOL_LOGOS: Record<string, string> = {
  hubspot: hubspotLogo,
  odoo: odooLogo,
  "odoo-recrutement": odooLogo,
  "zoho-crm": zohoLogo,
  "zoho-recruit": zohoLogo,
  pipedrive: pipedriveLogo,
  bitrix24: bitrix24Logo,
  workable: workableLogo,
  recruitee: recruiteeLogo,
  teamtailor: teamtailorLogo,
};

const monogram = (label: string) =>
  label
    .split(/\s+/)
    .map((w) => w[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

function ConnectorPanel({
  templates,
  templateId,
  onSource,
}: {
  templates: ContractTemplateSummary[];
  templateId: string;
  onSource: (s: Source, templateId?: string) => void;
}) {
  const crm = useQuery({ queryKey: ["drafting", "crm-sources"], queryFn: batchActions.crmSources });
  // Hiring tools feed CDDs, CRMs feed subcontracts: open on the one that fits the chosen model.
  const [kind, setKind] = useState<SourceKind>(templateId === "cdd-chantier" ? "ats" : "crm");
  useEffect(() => setKind(templateId === "cdd-chantier" ? "ats" : "crm"), [templateId]);
  const [picked, setPicked] = useState<Record<SourceKind, string | null>>({ ats: null, crm: null });
  const [loadingList, setLoadingList] = useState<string | null>(null);

  const all = crm.data ?? [];
  const tools = all.filter((s) => s.kind === kind);
  const tool = tools.find((s) => s.provider === picked[kind]) ?? tools[0];
  const tab = KIND_TABS.find((t) => t.kind === kind)!;

  const openList = async (provider: string, listId: string, tid: string) => {
    setLoadingList(listId);
    try {
      onSource({ kind: "crm", list: await batchActions.crmList(provider, listId) }, tid);
    } catch (e) {
      toast.error(extractErrorMessage(e));
    } finally {
      setLoadingList(null);
    }
  };

  return (
    <section className="bg-card border rounded-xl shadow-island p-6 flex flex-col gap-5">
      <div className="flex items-start gap-3">
        <span className="size-11 shrink-0 rounded-2xl bg-primary/10 grid place-items-center">
          <PlugsConnectedIcon className="size-6" />
        </span>
        <div className="flex flex-col gap-0.5">
          <h2 className="font-title text-lg font-bold">Depuis vos logiciels</h2>
          <p className="text-sm text-muted-foreground">{tab.hint}</p>
        </div>
      </div>

      <div role="tablist" className="grid grid-cols-2 gap-1 rounded-full bg-muted p-1">
        {KIND_TABS.map((t) => {
          const on = t.kind === kind;
          const count = all.filter((s) => s.kind === t.kind).length;
          return (
            <button
              key={t.kind}
              type="button"
              role="tab"
              aria-selected={on}
              onClick={() => setKind(t.kind)}
              className={cn(
                "relative inline-flex items-center justify-center gap-1.5 h-9 rounded-full text-sm font-medium transition-colors",
                on ? "text-foreground" : "text-muted-foreground hover:text-foreground",
              )}
            >
              {on && (
                <motion.span
                  layoutId="kind-tab"
                  className="absolute inset-0 rounded-full bg-card shadow-island"
                  transition={{ type: "spring", duration: 0.35, bounce: 0.15 }}
                />
              )}
              <span className="relative inline-flex items-center gap-1.5">
                <t.icon className="size-4" /> {t.label}
                {count > 0 && <span className="text-xs text-muted-foreground tabular-nums">{count}</span>}
              </span>
            </button>
          );
        })}
      </div>

      {crm.isLoading ? (
        <div className="h-56 rounded-xl bg-muted animate-pulse" />
      ) : crm.isError ? (
        <div className="flex items-center gap-3">
          <p className="text-sm text-destructive">Impossible de joindre les logiciels connectés.</p>
          <Button size="sm" variant="outline" onClick={() => crm.refetch()}>
            Réessayer
          </Button>
        </div>
      ) : (
        <>
          <div role="radiogroup" aria-label={tab.label} className="grid grid-cols-3 sm:grid-cols-5 gap-2">
            {tools.map((t) => {
              const on = t.provider === tool?.provider;
              return (
                <button
                  key={t.provider}
                  type="button"
                  role="radio"
                  aria-checked={on}
                  onClick={() => setPicked((p) => ({ ...p, [kind]: t.provider }))}
                  className={cn(
                    "flex flex-col items-center gap-1.5 rounded-xl border px-2 py-3 text-center transition-colors focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50",
                    on ? "bg-card border-primary/50 shadow-island" : "bg-background hover:bg-accent",
                  )}
                >
                  {TOOL_LOGOS[t.provider] ? (
                    <span className="size-9 rounded-lg grid place-items-center overflow-hidden bg-white" aria-hidden>
                      <img src={TOOL_LOGOS[t.provider]} alt="" className="size-8 object-contain" draggable={false} />
                    </span>
                  ) : (
                    <span
                      className={cn(
                        "size-9 rounded-lg grid place-items-center font-title text-sm font-bold transition-colors",
                        on ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground",
                      )}
                      aria-hidden
                    >
                      {monogram(t.label)}
                    </span>
                  )}
                  <span className="text-xs font-medium leading-tight">{t.label}</span>
                </button>
              );
            })}
          </div>

          <AnimatePresence mode="wait" initial={false}>
            {tool && (
              <motion.div
                key={tool.provider}
                initial={{ opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -4 }}
                transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
                className="flex flex-col gap-3"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex flex-col min-w-0">
                    <span className="text-sm font-semibold truncate">{tool.reads}</span>
                    <span className="text-xs text-muted-foreground truncate">
                      {tool.label} · {tool.portal}
                    </span>
                  </div>
                  <span
                    className={cn(
                      "shrink-0 inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium",
                      tool.connected ? "bg-green-500/10 text-green-700" : "bg-gray-500/10 text-gray-700",
                    )}
                  >
                    <LinkSimpleIcon weight="bold" className="size-3" />
                    {tool.connected ? "Connecté" : "Espace de démonstration"}
                  </span>
                </div>
                <ul className="flex flex-col gap-2">
                  {tool.lists.map((li) => {
                    const Icon = BATCHABLE[li.template_id]?.icon ?? ScalesIcon;
                    const noun = li.object === "candidates" ? "candidats" : li.object === "contacts" ? "contacts" : "affaires";
                    return (
                      <li key={li.id}>
                        <button
                          type="button"
                          onClick={() => openList(tool.provider, li.id, li.template_id)}
                          disabled={loadingList !== null}
                          className="group w-full flex items-center gap-3 rounded-xl border bg-background px-4 py-3 text-left transition-colors hover:border-primary/40 hover:bg-card disabled:opacity-60"
                        >
                          <Icon className="size-5 shrink-0" />
                          <span className="flex flex-col min-w-0 flex-1">
                            <span className="text-sm font-medium truncate">{li.label}</span>
                            <span className="text-xs text-muted-foreground">
                              {li.count} {noun} →{" "}
                              {templates.find((t) => t.template_id === li.template_id)?.title ?? li.template_id}
                            </span>
                          </span>
                          {loadingList === li.id ? (
                            <CircleNotchIcon className="size-4 animate-spin" />
                          ) : (
                            <ArrowRightIcon className="size-4 transition-transform group-hover:translate-x-0.5" />
                          )}
                        </button>
                      </li>
                    );
                  })}
                </ul>
                <p className="text-[11px] text-muted-foreground text-pretty">{tool.note}</p>
              </motion.div>
            )}
          </AnimatePresence>
        </>
      )}
    </section>
  );
}

// ============= Step 2: check every row, then create =============

function BatchReview({
  template,
  source,
  onSource,
  onBack,
}: {
  template: ContractTemplateSummary;
  source: Source;
  onSource: (s: Source) => void;
  onBack: () => void;
}) {
  const rows: DraftValues[] = useMemo(
    () => (source.kind === "csv" ? mapRows(source.csv.rows, source.mapping) : source.list.records.map((r) => r.values)),
    [source],
  );
  const sourceLabel = source.kind === "csv" ? source.fileName : `${source.list.provider_label} · ${source.list.label}`;
  const [filter, setFilter] = useState<"all" | "ok" | "flagged" | "invalid">("all");
  const [projectId, setProjectId] = useState<string>("none");
  const projects = useQuery({ queryKey: ["projects", "list"], queryFn: projectActions.listProjects });

  // The dry run: what each contract would be, from the server's own rules.
  const preview = useQuery({
    queryKey: ["drafting", "batch-preview", template.template_id, rows],
    queryFn: () => batchActions.run(template.template_id, { rows, dry_run: true }),
    placeholderData: (prev) => prev,
  });
  const create = useMutation({
    mutationFn: () =>
      batchActions.run(template.template_id, {
        rows,
        dry_run: false,
        project_id: projectId === "none" ? null : projectId,
        source: { kind: source.kind, label: sourceLabel },
      }),
    onError: (e) => toast.error(extractErrorMessage(e)),
  });

  if (create.data) {
    return <BatchDone result={create.data} template={template} projectId={projectId === "none" ? null : projectId} />;
  }

  const data = preview.data;
  const creatable = data ? data.summary.ok + data.summary.flagged : 0;
  const shown = (data?.results ?? []).filter((r) => filter === "all" || r.status === filter);
  const fields = template.fields;
  const unmapped =
    source.kind === "csv" ? fields.filter((f) => f.required && f.default == null && source.mapping[f.key] == null) : [];

  return (
    <div className="flex flex-col gap-5">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          <button onClick={onBack} className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground w-fit">
            <ArrowLeftIcon className="size-3" /> Changer de source
          </button>
          <h1 className="font-title text-2xl font-bold tracking-tight">{template.title} · {rows.length} lignes</h1>
          <p className="text-sm text-muted-foreground inline-flex items-center gap-1.5">
            {source.kind === "csv" ? (
              <FileCsvIcon className="size-4" />
            ) : source.list.kind === "ats" ? (
              <UserPlusIcon className="size-4" />
            ) : (
              <UsersThreeIcon className="size-4" />
            )}
            {sourceLabel}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Select value={projectId} onValueChange={setProjectId}>
            <SelectTrigger className="w-64 bg-card" aria-label="Chantier">
              <SelectValue placeholder="Rattacher à un chantier" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="none">Sans chantier</SelectItem>
              {(projects.data ?? []).map((p) => (
                <SelectItem key={p.id} value={p.id}>
                  {p.reference} · {p.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Button size="lg" onClick={() => create.mutate()} disabled={!data || creatable === 0 || create.isPending || preview.isFetching}>
            {create.isPending ? <CircleNotchIcon className="size-4 animate-spin" /> : <SparkleIcon className="size-4" />}
            {create.isPending ? "Création…" : `Créer ${creatable} contrat${creatable > 1 ? "s" : ""}`}
          </Button>
        </div>
      </header>

      {/* Column mapping */}
      <section className="bg-card border rounded-xl shadow-island p-5 flex flex-col gap-3">
        <div className="flex items-baseline justify-between gap-3">
          <h2 className="text-sm font-semibold">
            {source.kind === "csv" ? "Colonnes reconnues" : `Correspondance des champs ${source.list.provider_label}`}
          </h2>
          {source.kind === "csv" && (
            <span className="text-xs text-muted-foreground">
              {Object.values(source.mapping).filter((v) => v != null).length} / {source.csv.headers.length} colonnes utilisées
            </span>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          {fields.map((f) => {
            if (source.kind === "crm") {
              const expr = source.list.mapping[f.key];
              if (!expr) return null;
              return (
                <span key={f.key} className="inline-flex items-center gap-1.5 rounded-full bg-muted px-3 py-1 text-xs">
                  <code className="font-mono text-[11px] text-muted-foreground">{expr}</code>
                  <ArrowRightIcon className="size-3 text-muted-foreground" />
                  <span className="font-medium">{f.label_fr}</span>
                </span>
              );
            }
            const idx = source.mapping[f.key];
            return (
              <Select
                key={f.key}
                value={idx == null ? "none" : String(idx)}
                onValueChange={(v) =>
                  onSource({ ...source, mapping: { ...source.mapping, [f.key]: v === "none" ? null : Number(v) } })
                }
              >
                <SelectTrigger
                  size="sm"
                  className={cn(
                    "h-7 text-xs gap-1.5",
                    idx != null ? "bg-green-500/10! border-transparent" : f.default != null ? "bg-muted! border-transparent" : f.required ? "bg-red-500/10! border-transparent" : "",
                  )}
                >
                  <span className="font-medium">{f.label_fr}</span>
                  <span className="text-muted-foreground">
                    ← {idx != null ? source.csv.headers[idx] : f.default != null ? `défaut : ${f.default}` : "—"}
                  </span>
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="none">{f.default != null ? `Valeur par défaut (${f.default})` : "Aucune colonne"}</SelectItem>
                  {source.csv.headers.map((h, i) => (
                    <SelectItem key={i} value={String(i)}>
                      {h}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            );
          })}
        </div>
        {unmapped.length > 0 && (
          <p className="text-xs text-red-700">
            Obligatoire sans colonne : {unmapped.map((f) => f.label_fr).join(", ")}.
          </p>
        )}
      </section>

      {/* Summary */}
      {preview.isError ? (
        <div className="bg-card border rounded-xl shadow-island p-6 flex items-center gap-3">
          <p className="text-sm text-destructive">{extractErrorMessage(preview.error)}</p>
          <Button size="sm" variant="outline" onClick={() => preview.refetch()}>
            Réessayer
          </Button>
        </div>
      ) : !data ? (
        <div className="h-72 rounded-xl bg-muted animate-pulse" />
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-4">
            <SummaryTile label="Lignes lues" value={data.summary.total} active={filter === "all"} onClick={() => setFilter("all")} />
            <SummaryTile label="Conformes" value={data.summary.ok} tone="green" active={filter === "ok"} onClick={() => setFilter("ok")} />
            <SummaryTile label="À risque" value={data.summary.flagged} tone="orange" active={filter === "flagged"} onClick={() => setFilter("flagged")} hint="créés, avec leurs constats" />
            <SummaryTile label="Bloqués" value={data.summary.invalid} tone="red" active={filter === "invalid"} onClick={() => setFilter("invalid")} hint="ignorés à la création" />
          </div>
          <FindingDigest results={data.results} where={source.kind === "csv" ? "le fichier" : "la liste"} />
          <RowsTable results={shown} fields={fields} busy={preview.isFetching} />
        </>
      )}
    </div>
  );
}

function SummaryTile({
  label,
  value,
  tone,
  hint,
  active,
  onClick,
}: {
  label: string;
  value: number;
  tone?: "green" | "orange" | "red";
  hint?: string;
  active: boolean;
  onClick: () => void;
}) {
  const color = tone === "green" ? "text-green-700" : tone === "orange" ? "text-orange-700" : tone === "red" ? "text-red-700" : "text-foreground";
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={cn(
        "bg-card border rounded-xl p-4 text-left flex flex-col gap-1 transition-[border-color,box-shadow]",
        active ? "border-primary/50 shadow-island" : "hover:border-primary/30",
      )}
    >
      <span className="text-xs text-muted-foreground">{label}</span>
      <motion.span
        key={value}
        initial={{ opacity: 0, y: 4 }}
        animate={{ opacity: 1, y: 0 }}
        className={cn("font-title text-3xl font-bold tabular-nums", color)}
      >
        {value}
      </motion.span>
      {hint && <span className="text-[11px] text-muted-foreground">{hint}</span>}
    </button>
  );
}

// The issues of the whole file in one line each: "7 contrats : motif vague".
function FindingDigest({ results, where }: { results: BatchRowResult[]; where: string }) {
  const groups = useMemo(() => {
    const m = new Map<string, { title: string; article: string | null; count: number; severity: string }>();
    for (const r of results)
      for (const f of r.findings) {
        const key = f.title;
        const g = m.get(key) ?? { title: f.title, article: f.article_id, count: 0, severity: f.severity };
        g.count++;
        m.set(key, g);
      }
    return [...m.values()].sort((a, b) => b.count - a.count);
  }, [results]);
  if (!groups.length) return null;
  return (
    <section className="bg-card border rounded-xl shadow-island p-5 flex flex-col gap-3">
      <h2 className="text-sm font-semibold inline-flex items-center gap-1.5">
        <ShieldWarningIcon className="size-4 text-orange-700" /> Ce que les règles ont trouvé dans {where}
      </h2>
      <ul className="flex flex-col gap-2">
        {groups.map((g) => (
          <li key={g.title} className="flex flex-wrap items-center gap-2 text-sm">
            <span className="min-w-14 rounded-full bg-orange-500/10 text-orange-700 px-2 py-0.5 text-xs font-semibold tabular-nums text-center">
              {g.count} ×
            </span>
            <span className="text-pretty">{g.title}</span>
            {g.article && (
              <span className="inline-flex items-center gap-1 rounded-full bg-blue-500/10 text-blue-700 px-2 py-0.5 text-[11px] font-medium">
                <ScalesIcon weight="bold" className="size-3" /> {articleLabel(g.article)}
              </span>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

function ScoreBar({ score }: { score: number | null }) {
  if (score == null) return <span className="text-xs text-muted-foreground">—</span>;
  const pct = Math.round(score * 100);
  const color = pct >= 85 ? "bg-green-500" : pct >= 60 ? "bg-amber-500" : "bg-red-500";
  return (
    <span className="flex items-center gap-2">
      <span className="h-1.5 w-16 rounded-full bg-muted overflow-hidden">
        <span className={cn("block h-full rounded-full", color)} style={{ width: `${pct}%` }} />
      </span>
      <span className="text-xs tabular-nums font-medium w-7">{pct}</span>
    </span>
  );
}

function RowsTable({
  results,
  fields,
  busy,
  linkContracts = false,
}: {
  results: BatchRowResult[];
  fields: ContractTemplateSummary["fields"];
  busy?: boolean;
  linkContracts?: boolean;
}) {
  const detailKeys = ["poste", "date_debut", "date_fin", "montant", "prestations"].filter((k) => fields.some((f) => f.key === k)).slice(0, 2);
  const label = (k: string) => fields.find((f) => f.key === k)?.label_fr ?? k;
  if (!results.length) {
    return <p className="text-sm text-muted-foreground bg-card border rounded-xl p-6">Aucune ligne dans cette catégorie.</p>;
  }
  return (
    <div className={cn("bg-card border rounded-xl shadow-island overflow-hidden transition-opacity", busy && "opacity-60")}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-muted/60 text-left">
            <tr>
              <th className="px-4 py-3 font-medium w-12">#</th>
              <th className="px-4 py-3 font-medium min-w-48">{fields.some((f) => f.key === "salarie") ? "Salarié" : "Sous-traitant"}</th>
              {detailKeys.map((k) => (
                <th key={k} className="px-4 py-3 font-medium whitespace-nowrap">
                  {label(k)}
                </th>
              ))}
              <th className="px-4 py-3 font-medium">Score</th>
              <th className="px-4 py-3 font-medium">Points à revoir</th>
              <th className="px-4 py-3 font-medium text-right">Statut</th>
            </tr>
          </thead>
          <tbody>
            {results.map((r, i) => {
              const pill = STATUS_PILL[r.status];
              const Icon = pill.icon;
              const issue = r.errors[0]?.message ?? r.findings[0]?.title;
              const art = r.errors.length ? null : r.findings[0]?.article_id;
              return (
                <motion.tr
                  key={r.row}
                  initial={linkContracts ? { opacity: 0, x: -6 } : false}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: linkContracts ? Math.min(i, 60) * 0.025 : 0, duration: 0.25 }}
                  className="border-t hover:bg-muted/30"
                >
                  <td className="px-4 py-3 text-xs text-muted-foreground tabular-nums">{r.row}</td>
                  <td className="px-4 py-3 max-w-72">
                    {linkContracts && r.contract_id ? (
                      <Link to="/contracts/$id" params={{ id: r.contract_id }} className="font-medium hover:underline underline-offset-4 line-clamp-1">
                        {shortTitle(r.title)}
                      </Link>
                    ) : (
                      <span className="font-medium line-clamp-1">{shortTitle(r.title)}</span>
                    )}
                  </td>
                  {detailKeys.map((k) => (
                    <td key={k} className="px-4 py-3 text-muted-foreground whitespace-nowrap max-w-56 truncate">
                      {formatValue(r.values[k])}
                    </td>
                  ))}
                  <td className="px-4 py-3">
                    <ScoreBar score={r.score} />
                  </td>
                  <td className="px-4 py-3 max-w-80">
                    {issue ? (
                      <span className="flex flex-col gap-1">
                        <span className="text-xs text-pretty line-clamp-2">
                          {issue}
                          {r.findings.length + r.errors.length > 1 && (
                            <span className="text-muted-foreground"> · +{r.findings.length + r.errors.length - 1}</span>
                          )}
                        </span>
                        {art && (
                          <span className="inline-flex w-fit items-center gap-1 rounded-full bg-blue-500/10 text-blue-700 px-2 py-0.5 text-[11px] font-medium">
                            <ScalesIcon weight="bold" className="size-3" /> {articleLabel(art)}
                          </span>
                        )}
                      </span>
                    ) : (
                      <span className="text-xs text-muted-foreground">Toutes les mentions obligatoires</span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <span className={cn("inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium whitespace-nowrap", pill.className)}>
                      <Icon weight="bold" className="size-3.5" /> {pill.label}
                    </span>
                  </td>
                </motion.tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// "CDD de chantier — Yacine Khelifi" -> "Yacine Khelifi": the template is in the page title.
function shortTitle(title: string) {
  return title.split(" — ").pop() || title;
}

function formatValue(v: string | number | undefined) {
  if (v == null || v === "") return "—";
  if (typeof v === "number") return new Intl.NumberFormat("fr-DZ").format(v);
  const iso = v.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  return iso ? `${iso[3]}/${iso[2]}/${iso[1]}` : v;
}

// ============= Step 3: created =============

function BatchDone({
  result,
  template,
  projectId,
}: {
  result: BatchResult;
  template: ContractTemplateSummary;
  projectId: string | null;
}) {
  const created = result.results.filter((r) => r.contract_id);
  const [shownCount, setShownCount] = useState(0);
  // Count up as the rows come in: the contracts are all created already.
  useEffect(() => {
    if (shownCount >= created.length) return;
    const t = setTimeout(() => setShownCount((n) => Math.min(created.length, n + Math.max(1, Math.ceil(created.length / 40)))), 25);
    return () => clearTimeout(t);
  }, [shownCount, created.length]);
  const done = shownCount >= created.length;

  return (
    <div className="flex flex-col gap-5">
      <section className="bg-card border rounded-xl shadow-island p-8 flex flex-col md:flex-row md:items-center gap-6">
        <div className="relative size-24 shrink-0">
          <svg viewBox="0 0 36 36" className="size-24 -rotate-90">
            <circle cx="18" cy="18" r="15.5" fill="none" className="stroke-muted" strokeWidth="3" />
            <motion.circle
              cx="18"
              cy="18"
              r="15.5"
              fill="none"
              className="stroke-primary"
              strokeWidth="3"
              strokeLinecap="round"
              strokeDasharray="97.4"
              animate={{ strokeDashoffset: 97.4 * (1 - (created.length ? shownCount / created.length : 1)) }}
              transition={{ ease: "linear", duration: 0.05 }}
            />
          </svg>
          <span className="absolute inset-0 grid place-items-center">
            {done ? (
              <motion.span initial={{ scale: 0.5, opacity: 0 }} animate={{ scale: 1, opacity: 1 }}>
                <CheckCircleIcon weight="fill" className="size-10 text-green-700" />
              </motion.span>
            ) : (
              <span className="font-title text-xl font-bold tabular-nums">{shownCount}</span>
            )}
          </span>
        </div>
        <div className="flex flex-col gap-2 flex-1">
          <h1 className="font-title text-2xl font-bold tracking-tight">
            <span className="tabular-nums">{shownCount}</span> {template.title.toLowerCase().startsWith("contrat") ? "contrats" : `${template.title}`} créés et vérifiés
          </h1>
          <p className="text-sm text-muted-foreground text-pretty">
            {result.summary.flagged > 0 && (
              <>
                <span className="font-semibold text-orange-700">{result.summary.flagged} à risque</span>, avec leurs constats et les
                articles cités.{" "}
              </>
            )}
            {result.summary.invalid > 0 && <>{result.summary.invalid} ligne{result.summary.invalid > 1 ? "s" : ""} ignorée{result.summary.invalid > 1 ? "s" : ""} (données manquantes). </>}
            Chaque contrat est en revue, prêt à être corrigé, envoyé à un avocat ou signé.
          </p>
          <div className="flex flex-wrap gap-2 pt-2">
            {projectId ? (
              <Link to="/projects/$id" params={{ id: projectId }}>
                <Button>
                  Ouvrir le chantier <ArrowRightIcon className="size-4" />
                </Button>
              </Link>
            ) : (
              <Link to="/contracts">
                <Button>
                  Voir les contrats <ArrowRightIcon className="size-4" />
                </Button>
              </Link>
            )}
            <Link to="/contracts/create/batch" reloadDocument>
              <Button variant="outline">Nouveau lot</Button>
            </Link>
          </div>
        </div>
      </section>
      <RowsTable results={result.results.slice(0, Math.max(shownCount, done ? result.results.length : 0))} fields={template.fields} linkContracts />
    </div>
  );
}

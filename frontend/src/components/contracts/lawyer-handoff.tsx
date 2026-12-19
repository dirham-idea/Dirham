import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import { toast } from "sonner";
import {
  ArrowRightIcon,
  CheckCircleIcon,
  CheckIcon,
  CircleNotchIcon,
  ClockIcon,
  EnvelopeOpenIcon,
  GavelIcon,
  LightningIcon,
  PaperPlaneTiltIcon,
  ScalesIcon,
  SealCheckIcon,
  WarningCircleIcon,
} from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { extractErrorMessage } from "@/actions/api";
import type { ContractDocument } from "@/actions/contracts";
import {
  handoffActions,
  handoffKeys,
  OPEN_HANDOFF,
  type LawyerHandoff,
  type PartnerLawyer,
} from "@/actions/handoffs";
import { cn } from "@/lib/utils";

// "Faire valider par un avocat partenaire" (Law 13-07): Dirham points at the
// law, a partner lawyer gives the opinion. The button sends the contract and
// the findings the client picks to the lawyer's queue; the panel follows the
// file until the opinion comes back onto the contract.

const SEVERITY_RANK: Record<string, number> = { critical: 0, high: 1, medium: 2, low: 3, info: 4 };
const SEVERITY_PILL: Record<string, { label: string; className: string }> = {
  critical: { label: "Critique", className: "bg-red-500/10 text-red-700" },
  high: { label: "Élevé", className: "bg-orange-500/10 text-orange-700" },
  medium: { label: "Moyen", className: "bg-amber-500/10 text-amber-700" },
  low: { label: "Faible", className: "bg-gray-500/10 text-gray-700" },
  info: { label: "Info", className: "bg-blue-500/10 text-blue-700" },
};

const STATUS_PILL: Record<LawyerHandoff["status"], { label: string; className: string; icon: typeof ClockIcon }> = {
  sent: { label: "En attente de l'avocat", className: "bg-blue-500/10 text-blue-700", icon: PaperPlaneTiltIcon },
  in_review: { label: "En revue", className: "bg-amber-500/10 text-amber-700", icon: EnvelopeOpenIcon },
  validated: { label: "Validé par l'avocat", className: "bg-green-500/10 text-green-700", icon: SealCheckIcon },
  changes_requested: { label: "Modifications demandées", className: "bg-orange-500/10 text-orange-700", icon: WarningCircleIcon },
  cancelled: { label: "Retiré", className: "bg-gray-500/10 text-gray-700", icon: ClockIcon },
};

const fmtDA = (n: number) => `${new Intl.NumberFormat("fr-DZ").format(n)} DA`;
const initials = (name: string) =>
  name
    .replace(/^Me\s+/, "")
    .split(/[\s-]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0])
    .join("")
    .toUpperCase();

function articleLabel(id: string) {
  // DZ-LOI-90-11-art-12 -> "Loi 90-11, art. 12"
  const m = id.match(/^[A-Z]{2}-([A-Z]+)-(.+)-art-(\d+)$/);
  if (!m) return id;
  const kind = m[1] === "LOI" ? "Loi" : m[1] === "DP" ? "Décret" : m[1] === "ORD" ? "Ordonnance" : m[1];
  return `${kind} ${m[2]}, art. ${m[3]}`;
}

function dueIn(due: string | null) {
  if (!due) return null;
  const ms = new Date(due).getTime() - Date.now();
  if (ms <= 0) return "délai dépassé";
  const h = Math.round(ms / 3_600_000);
  return h >= 48 ? `réponse sous ${Math.round(h / 24)} j` : `réponse sous ${Math.max(h, 1)} h`;
}

function Avatar({ name, size = "md" }: { name: string; size?: "md" | "lg" }) {
  return (
    <span
      aria-hidden
      className={cn(
        "shrink-0 rounded-full bg-primary/10 text-foreground grid place-items-center font-title font-bold",
        size === "lg" ? "size-12 text-base" : "size-10 text-sm",
      )}
    >
      {initials(name)}
    </span>
  );
}

function StatusPill({ status }: { status: LawyerHandoff["status"] }) {
  const s = STATUS_PILL[status];
  const Icon = s.icon;
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium", s.className)}>
      <Icon weight="bold" className="size-3.5" /> {s.label}
    </span>
  );
}

export function useContractHandoffs(contractId: string) {
  return useQuery({ queryKey: handoffKeys.contract(contractId), queryFn: () => handoffActions.forContract(contractId) });
}

// ============= The button (contract banner) =============

export function LawyerHandoffAction({ contract, canEdit }: { contract: ContractDocument; canEdit: boolean }) {
  const [open, setOpen] = useState(false);
  const handoffs = useContractHandoffs(contract._id);
  const current = handoffs.data?.find((h) => OPEN_HANDOFF.includes(h.status));

  let pill: ReactNode = null;
  if (current) {
    const s = STATUS_PILL[current.status];
    const Icon = s.icon;
    pill = (
      <a
        href="#lawyer-handoff"
        onClick={(e) => {
          e.preventDefault();
          const el = document.getElementById("lawyer-handoff");
          if (el) window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - 96, behavior: "smooth" });
        }}
        className={cn(
          "inline-flex h-8 items-center gap-1.5 rounded-full px-3 text-xs font-medium transition-opacity hover:opacity-80",
          s.className,
        )}
      >
        <Icon weight="bold" className="size-3.5" />
        Chez {current.partner.name} · {s.label.toLowerCase()}
      </a>
    );
  }

  const button = (
    <Button variant="outline" size="sm" disabled={!canEdit || handoffs.isLoading} onClick={() => setOpen(true)}>
      <GavelIcon className="size-4 mr-1.5" />
      Faire valider par un avocat
    </Button>
  );

  return (
    <>
      {pill ?? (canEdit ? (
        button
      ) : (
        <Tooltip>
          <TooltipTrigger asChild>
            <span>{button}</span>
          </TooltipTrigger>
          <TooltipContent>Réservé aux éditeurs de ce contrat.</TooltipContent>
        </Tooltip>
      ))}
      <HandoffDialog contract={contract} open={open} onOpenChange={setOpen} />
    </>
  );
}

// ============= The dialog =============

function HandoffDialog({
  contract,
  open,
  onOpenChange,
}: {
  contract: ContractDocument;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const qc = useQueryClient();
  const partners = useQuery({
    queryKey: handoffKeys.partners(contract.category),
    queryFn: () => handoffActions.partners(contract.category),
    enabled: open,
  });
  const findings = useMemo(
    () =>
      [...(contract.risks ?? [])].sort(
        (a, b) => (SEVERITY_RANK[a.severity] ?? 9) - (SEVERITY_RANK[b.severity] ?? 9),
      ),
    [contract.risks],
  );
  const [partnerId, setPartnerId] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [note, setNote] = useState("");
  const [urgent, setUrgent] = useState(false);
  const [sent, setSent] = useState<LawyerHandoff | null>(null);

  // Fresh form on every open: the recommended lawyer, and the findings that
  // block a green score (critical and high) already ticked.
  useEffect(() => {
    if (!open) return;
    setSent(null);
    setNote("");
    setUrgent(false);
    setSelected(new Set(findings.filter((f) => (SEVERITY_RANK[f.severity] ?? 9) <= 1).map((f) => f.finding_id)));
  }, [open, findings]);
  useEffect(() => {
    if (open && partners.data?.length && !partnerId) setPartnerId(partners.data[0].id);
  }, [open, partners.data, partnerId]);

  const partner = partners.data?.find((p) => p.id === partnerId) ?? null;

  const send = useMutation({
    mutationFn: () =>
      handoffActions.create(contract._id, {
        partner_id: partnerId!,
        finding_ids: findings.filter((f) => selected.has(f.finding_id)).map((f) => f.finding_id),
        note: note.trim() || undefined,
        urgent,
      }),
    onSuccess: (h) => {
      setSent(h);
      qc.setQueryData(handoffKeys.contract(contract._id), (old: LawyerHandoff[] | undefined) => [h, ...(old ?? [])]);
      toast.success(`Dossier ${h.reference} envoyé à ${h.partner.name}`);
    },
    onError: (e) => toast.error(extractErrorMessage(e)),
  });

  const toggle = (id: string) =>
    setSelected((s) => {
      const n = new Set(s);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-4xl p-0 gap-0 overflow-hidden">
        <AnimatePresence mode="wait" initial={false}>
          {sent ? (
            <SentState key="sent" handoff={sent} onClose={() => onOpenChange(false)} />
          ) : (
            <motion.div
              key="form"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0, transition: { duration: 0.12 } }}
              className="flex flex-col max-h-[88vh]"
            >
              <DialogHeader className="px-6 pt-6 pb-4 border-b bg-card">
                <DialogTitle className="font-title text-xl flex items-center gap-2">
                  <ScalesIcon weight="duotone" className="size-6" />
                  Faire valider par un avocat partenaire
                </DialogTitle>
                <DialogDescription className="text-pretty">
                  L'avocat reçoit le contrat, son score et les constats que vous choisissez, avec les articles cités.
                  Son avis revient sur ce contrat.
                </DialogDescription>
              </DialogHeader>

              <div className="grid md:grid-cols-[1.05fr_1fr] min-h-0 overflow-y-auto">
                {/* Partners */}
                <section className="p-6 flex flex-col gap-3 border-b md:border-b-0 md:border-r" aria-label="Avocat">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Avocat</h3>
                  {partners.isPending ? (
                    [0, 1, 2].map((i) => <div key={i} className="h-24 rounded-xl bg-muted animate-pulse" />)
                  ) : partners.isError ? (
                    <div className="flex items-center gap-3">
                      <p className="text-sm text-destructive">Impossible de charger les avocats partenaires.</p>
                      <Button size="sm" variant="outline" onClick={() => partners.refetch()}>
                        Réessayer
                      </Button>
                    </div>
                  ) : (
                    <div role="radiogroup" className="flex flex-col gap-2">
                      {(partners.data ?? []).map((p, i) => (
                        <PartnerCard
                          key={p.id}
                          partner={p}
                          recommended={i === 0 && !!p.match}
                          selected={p.id === partnerId}
                          onSelect={() => setPartnerId(p.id)}
                        />
                      ))}
                    </div>
                  )}
                </section>

                {/* The file */}
                <section className="p-6 flex flex-col gap-5" aria-label="Dossier">
                  <div className="flex flex-col gap-3">
                    <div className="flex items-baseline justify-between gap-3">
                      <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Dossier</h3>
                      {contract.compliance_score != null && (
                        <span className="text-xs text-muted-foreground">
                          Score actuel{" "}
                          <span className="font-semibold text-foreground tabular-nums">
                            {Math.round(contract.compliance_score * 100)}
                          </span>
                          /100
                        </span>
                      )}
                    </div>
                    <p className="text-sm font-medium leading-snug">{contract.file_name}</p>
                  </div>

                  <div className="flex flex-col gap-2">
                    <div className="flex items-baseline justify-between">
                      <span className="text-sm font-medium">Constats à faire examiner</span>
                      <span className="text-xs text-muted-foreground tabular-nums">
                        {selected.size}/{findings.length}
                      </span>
                    </div>
                    {findings.length === 0 ? (
                      <p className="text-sm text-muted-foreground rounded-xl bg-muted/50 p-3">
                        Aucun constat sur ce contrat. L'avocat relira le contrat entier.
                      </p>
                    ) : (
                      <ul className="flex flex-col gap-1.5 max-h-56 overflow-y-auto pr-1">
                        {findings.map((f) => {
                          const sev = SEVERITY_PILL[f.severity] ?? SEVERITY_PILL.info;
                          const art = f.law_references?.[0]?.article_id;
                          return (
                            <li key={f.finding_id}>
                              <label className="flex items-start gap-3 rounded-xl border bg-card p-3 cursor-pointer transition-colors hover:bg-muted/40 has-[:checked]:border-primary/40 has-[:checked]:bg-primary/5">
                                <Checkbox
                                  checked={selected.has(f.finding_id)}
                                  onCheckedChange={() => toggle(f.finding_id)}
                                  className="mt-0.5"
                                />
                                <span className="flex flex-col gap-1 min-w-0">
                                  <span className="text-sm leading-snug text-pretty">{f.title}</span>
                                  <span className="flex flex-wrap items-center gap-1.5">
                                    <span className={cn("rounded-full px-2 py-0.5 text-[11px] font-medium", sev.className)}>
                                      {sev.label}
                                    </span>
                                    {art && (
                                      <span className="inline-flex items-center gap-1 rounded-full bg-blue-500/10 text-blue-700 px-2 py-0.5 text-[11px] font-medium">
                                        <ScalesIcon weight="bold" className="size-3" /> {articleLabel(art)}
                                      </span>
                                    )}
                                  </span>
                                </span>
                              </label>
                            </li>
                          );
                        })}
                      </ul>
                    )}
                  </div>

                  <div className="flex flex-col gap-2">
                    <label htmlFor="handoff-note" className="text-sm font-medium">
                      Votre question à l'avocat <span className="text-muted-foreground font-normal">(facultatif)</span>
                    </label>
                    <Textarea
                      id="handoff-note"
                      value={note}
                      onChange={(e) => setNote(e.target.value)}
                      placeholder="Ex. : le contrat doit être signé lundi. Le motif suffit-il pour le lot 3 ?"
                      rows={3}
                      maxLength={2000}
                    />
                  </div>

                  <label className="flex items-center gap-3 rounded-xl border bg-card p-3 cursor-pointer has-[:checked]:border-primary/40">
                    <Checkbox checked={urgent} onCheckedChange={(v) => setUrgent(v === true)} />
                    <span className="flex flex-col">
                      <span className="text-sm font-medium inline-flex items-center gap-1.5">
                        <LightningIcon weight="fill" className="size-3.5 text-primary" /> Urgent
                      </span>
                      <span className="text-xs text-muted-foreground">Réponse sous 12 h au lieu du délai habituel.</span>
                    </span>
                  </label>
                </section>
              </div>

              <footer className="flex flex-col-reverse gap-3 sm:flex-row sm:items-center sm:justify-between px-6 py-4 border-t bg-card">
                <p className="text-xs text-muted-foreground max-w-sm text-pretty">
                  Dirham est un outil documentaire, pas un avis juridique. L'avis est rendu par l'avocat.
                </p>
                <div className="flex items-center gap-3">
                  {partner && (
                    <span className="hidden sm:inline text-xs text-muted-foreground tabular-nums">
                      {fmtDA(partner.fee_da)} · {urgent ? "sous 12 h" : `sous ${partner.response_hours} h`}
                    </span>
                  )}
                  <Button onClick={() => send.mutate()} disabled={!partner || send.isPending}>
                    {send.isPending ? (
                      <CircleNotchIcon className="size-4 animate-spin" />
                    ) : (
                      <PaperPlaneTiltIcon className="size-4" />
                    )}
                    {partner ? `Envoyer à ${partner.name}` : "Choisir un avocat"}
                  </Button>
                </div>
              </footer>
            </motion.div>
          )}
        </AnimatePresence>
      </DialogContent>
    </Dialog>
  );
}

function PartnerCard({
  partner: p,
  recommended,
  selected,
  onSelect,
}: {
  partner: PartnerLawyer;
  recommended: boolean;
  selected: boolean;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={selected}
      onClick={onSelect}
      className={cn(
        "relative flex items-start gap-3 rounded-xl border bg-card p-3.5 text-left transition-[border-color,box-shadow,background-color] duration-200 focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50",
        selected ? "border-primary/60 bg-primary/5 shadow-island" : "hover:border-primary/30",
      )}
    >
      <Avatar name={p.name} />
      <span className="flex flex-col gap-1 min-w-0 flex-1">
        <span className="flex items-center gap-2 flex-wrap">
          <span className="font-semibold text-sm">{p.name}</span>
          {recommended && (
            <span className="rounded-full bg-green-500/10 text-green-700 px-2 py-0.5 text-[11px] font-medium">
              Recommandé pour ce contrat
            </span>
          )}
        </span>
        <span className="text-xs text-muted-foreground">
          {p.firm} · {p.bar}
        </span>
        <span className="flex flex-wrap gap-1 mt-1">
          {p.specialties.map((s) => (
            <span key={s} className="rounded-full bg-muted px-2 py-0.5 text-[11px] font-medium">
              {s}
            </span>
          ))}
        </span>
        <span className="flex items-center gap-3 mt-1 text-[11px] text-muted-foreground tabular-nums">
          <span className="inline-flex items-center gap-1">
            <ClockIcon className="size-3" /> sous {p.response_hours} h
          </span>
          <span>{fmtDA(p.fee_da)}</span>
          <span className="uppercase">{p.languages.join(" · ")}</span>
        </span>
      </span>
      <span
        aria-hidden
        className={cn(
          "size-5 shrink-0 rounded-full border grid place-items-center transition-colors",
          selected ? "bg-primary border-primary text-primary-foreground" : "bg-background",
        )}
      >
        {selected && <CheckIcon weight="bold" className="size-3" />}
      </span>
    </button>
  );
}

function SentState({ handoff, onClose }: { handoff: LawyerHandoff; onClose: () => void }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
      className="flex flex-col items-center text-center gap-5 px-8 py-12"
    >
      <motion.span
        initial={{ scale: 0.6, opacity: 0 }}
        animate={{ scale: 1, opacity: 1 }}
        transition={{ type: "spring", stiffness: 260, damping: 18, delay: 0.05 }}
        className="size-16 rounded-full bg-green-500/10 grid place-items-center"
      >
        <CheckCircleIcon weight="fill" className="size-9 text-green-700" />
      </motion.span>
      <div className="flex flex-col gap-1.5">
        <DialogTitle className="font-title text-xl">Dossier envoyé à {handoff.partner.name}</DialogTitle>
        <DialogDescription>
          {handoff.partner.firm} · {handoff.partner.bar}
        </DialogDescription>
      </div>
      <div className="flex flex-wrap justify-center gap-2 text-xs">
        <span className="rounded-full bg-muted px-3 py-1 font-medium tabular-nums">Réf. {handoff.reference}</span>
        <span className="rounded-full bg-muted px-3 py-1 font-medium">
          {handoff.findings.length === 0
            ? "Relecture complète"
            : `${handoff.findings.length} constat${handoff.findings.length > 1 ? "s" : ""} joint${handoff.findings.length > 1 ? "s" : ""}`}
        </span>
        <span className="rounded-full bg-blue-500/10 text-blue-700 px-3 py-1 font-medium">{dueIn(handoff.due_at)}</span>
      </div>
      <p className="text-sm text-muted-foreground max-w-md text-pretty">
        Le contrat garde son statut pendant la revue. Son avis s'affichera en haut de ce contrat.
      </p>
      <Button onClick={onClose}>
        Suivre le dossier <ArrowRightIcon className="size-4" />
      </Button>
    </motion.div>
  );
}

// ============= The panel (Report tab) =============

const STEPS: { key: string; label: string }[] = [
  { key: "sent", label: "Envoyé" },
  { key: "in_review", label: "Ouvert par l'avocat" },
  { key: "opinion", label: "Avis rendu" },
];

function stepIndex(status: LawyerHandoff["status"]) {
  if (status === "sent") return 0;
  if (status === "in_review") return 1;
  return 2;
}

export function LawyerHandoffPanel({ contractId, canEdit }: { contractId: string; canEdit: boolean }) {
  const qc = useQueryClient();
  const handoffs = useContractHandoffs(contractId);
  const [recording, setRecording] = useState(false);
  const [verdict, setVerdict] = useState<"validated" | "changes_requested">("validated");
  const [opinion, setOpinion] = useState("");

  const update = (h: LawyerHandoff) =>
    qc.setQueryData(handoffKeys.contract(contractId), (old: LawyerHandoff[] | undefined) =>
      (old ?? []).map((x) => (x.id === h.id ? h : x)),
    );
  const onError = (e: unknown) => toast.error(extractErrorMessage(e));
  const review = useMutation({ mutationFn: (id: string) => handoffActions.markInReview(id), onSuccess: update, onError });
  const cancel = useMutation({
    mutationFn: (id: string) => handoffActions.cancel(id),
    onSuccess: (h) => {
      update(h);
      toast("Demande retirée");
    },
    onError,
  });
  const record = useMutation({
    mutationFn: (id: string) => handoffActions.recordOpinion(id, { verdict, note: opinion.trim() || undefined }),
    onSuccess: (h) => {
      update(h);
      setRecording(false);
      setOpinion("");
      toast.success(h.status === "validated" ? "Contrat validé par l'avocat" : "Avis enregistré : modifications demandées");
    },
    onError,
  });

  if (handoffs.isLoading) return <div className="h-40 rounded-xl bg-muted animate-pulse" />;
  if (handoffs.isError) {
    return (
      <div className="bg-card border rounded-xl shadow-island p-6 flex items-center gap-3">
        <p className="text-sm text-destructive">Impossible de charger la validation par l'avocat.</p>
        <Button size="sm" variant="outline" onClick={() => handoffs.refetch()}>
          Réessayer
        </Button>
      </div>
    );
  }
  const h = handoffs.data?.find((x) => x.status !== "cancelled");
  if (!h) return null;

  const open = OPEN_HANDOFF.includes(h.status);
  const at = stepIndex(h.status);
  const opinionEvent = [...h.events].reverse().find((e) => e.status === "validated" || e.status === "changes_requested");

  return (
    <section id="lawyer-handoff" className="bg-card border rounded-xl shadow-island p-6 flex flex-col gap-6 scroll-mt-24">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-start gap-3">
          <Avatar name={h.partner.name} size="lg" />
          <div className="flex flex-col gap-0.5">
            <p className="text-xs text-muted-foreground">Validation par un avocat partenaire</p>
            <h3 className="font-title text-lg font-bold leading-tight">{h.partner.name}</h3>
            <p className="text-xs text-muted-foreground">
              {h.partner.firm} · {h.partner.bar} · Réf. <span className="tabular-nums">{h.reference}</span>
            </p>
          </div>
        </div>
        <div className="flex flex-col items-end gap-1.5">
          <StatusPill status={h.status} />
          {open && (
            <span className="text-xs text-muted-foreground inline-flex items-center gap-1">
              <ClockIcon className="size-3" /> {dueIn(h.due_at)}
              {h.urgent && <span className="text-foreground font-medium"> · urgent</span>}
            </span>
          )}
        </div>
      </header>

      {/* Stepper */}
      <ol className="grid grid-cols-3 gap-2" aria-label="Avancement">
        {STEPS.map((s, i) => {
          // Done up to the last event; the next step is the one waiting.
          const done = i <= at;
          const current = open && i === at + 1;
          const event =
            i === 0 ? h.events[0] : i === 1 ? h.events.find((e) => e.status === "in_review") : opinionEvent;
          return (
            <li key={s.key} className="flex flex-col gap-2">
              <div className="h-1.5 rounded-full bg-muted overflow-hidden">
                <motion.div
                  className={cn(
                    "h-full rounded-full",
                    h.status === "changes_requested" && i === 2 ? "bg-orange-500" : "bg-gradient-to-r from-primary to-secondary",
                  )}
                  initial={{ width: 0 }}
                  animate={{ width: done ? "100%" : current ? ["8%", "40%", "8%"] : "0%" }}
                  transition={current ? { duration: 2.4, repeat: Infinity, ease: "easeInOut" } : { duration: 0.6, delay: i * 0.12, ease: [0.22, 1, 0.36, 1] }}
                />
              </div>
              <span className={cn("text-xs font-medium", done || current ? "text-foreground" : "text-muted-foreground")}>
                {s.label}
              </span>
              {event && (
                <span className="text-[11px] text-muted-foreground tabular-nums">
                  {new Date(event.at).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" })}
                </span>
              )}
            </li>
          );
        })}
      </ol>

      <div className="grid gap-4 md:grid-cols-2">
        <div className="flex flex-col gap-2">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
            Constats envoyés ({h.findings.length})
          </h4>
          {h.findings.length === 0 ? (
            <p className="text-sm text-muted-foreground">Relecture du contrat entier.</p>
          ) : (
            <ul className="flex flex-col gap-1.5">
              {h.findings.map((f) => {
                const sev = SEVERITY_PILL[f.severity] ?? SEVERITY_PILL.info;
                return (
                  <li key={f.finding_id} className="flex items-start gap-2 text-sm">
                    <span className={cn("mt-0.5 shrink-0 rounded-full px-2 py-0.5 text-[11px] font-medium", sev.className)}>
                      {sev.label}
                    </span>
                    <span className="text-pretty leading-snug">
                      {f.title}
                      {f.articles[0] && (
                        <span className="text-muted-foreground"> · {articleLabel(f.articles[0])}</span>
                      )}
                    </span>
                  </li>
                );
              })}
            </ul>
          )}
          {h.note && (
            <blockquote className="mt-2 rounded-xl bg-muted/50 p-3 text-sm text-pretty">
              <span className="block text-[11px] text-muted-foreground mb-1">
                Question de {h.requested_by_name ?? "l'équipe"}
              </span>
              {h.note}
            </blockquote>
          )}
        </div>

        <div className="flex flex-col gap-3">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Avis de l'avocat</h4>
          {!open ? (
            <div
              className={cn(
                "rounded-xl p-4 flex flex-col gap-2",
                h.status === "validated" ? "bg-green-500/10" : "bg-orange-500/10",
              )}
            >
              <StatusPill status={h.status} />
              <p className="text-sm text-pretty">{h.opinion ?? "Aucun commentaire."}</p>
            </div>
          ) : recording ? (
            <div className="flex flex-col gap-3">
              <div role="radiogroup" className="grid grid-cols-2 gap-2">
                {(["validated", "changes_requested"] as const).map((v) => (
                  <button
                    key={v}
                    type="button"
                    role="radio"
                    aria-checked={verdict === v}
                    onClick={() => setVerdict(v)}
                    className={cn(
                      "rounded-full border px-3 h-9 text-sm font-medium transition-colors",
                      verdict === v
                        ? v === "validated"
                          ? "border-green-600/40 bg-green-500/10 text-green-700"
                          : "border-orange-600/40 bg-orange-500/10 text-orange-700"
                        : "bg-background hover:bg-accent",
                    )}
                  >
                    {v === "validated" ? "Validé" : "Modifications"}
                  </button>
                ))}
              </div>
              <Textarea
                value={opinion}
                onChange={(e) => setOpinion(e.target.value)}
                rows={3}
                placeholder="L'avis de l'avocat, tel qu'il l'a donné."
              />
              <div className="flex justify-end gap-2">
                <Button variant="ghost" size="sm" onClick={() => setRecording(false)}>
                  Annuler
                </Button>
                <Button size="sm" onClick={() => record.mutate(h.id)} disabled={record.isPending}>
                  {record.isPending && <CircleNotchIcon className="size-4 animate-spin" />}
                  Enregistrer l'avis
                </Button>
              </div>
            </div>
          ) : (
            <div className="flex flex-col gap-3">
              <p className="text-sm text-muted-foreground text-pretty">
                {h.status === "sent"
                  ? `Le dossier est dans la file de ${h.partner.name}.`
                  : `${h.partner.name} examine le contrat et les constats.`}
              </p>
              {canEdit && (
                <div className="flex flex-wrap gap-2">
                  {h.status === "sent" && (
                    <Button variant="outline" size="sm" onClick={() => review.mutate(h.id)} disabled={review.isPending}>
                      <EnvelopeOpenIcon className="size-4" /> Marquer comme ouvert
                    </Button>
                  )}
                  <Button size="sm" onClick={() => setRecording(true)}>
                    <SealCheckIcon className="size-4" /> Enregistrer l'avis
                  </Button>
                  <Button variant="ghost" size="sm" onClick={() => cancel.mutate(h.id)} disabled={cancel.isPending}>
                    Retirer la demande
                  </Button>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

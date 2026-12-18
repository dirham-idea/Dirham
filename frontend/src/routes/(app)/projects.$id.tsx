import { useEffect, useMemo, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import {
  CalendarDotsIcon,
  CircleNotchIcon,
  CoinsIcon,
  FileTextIcon,
  LockKeyIcon,
  TrendUpIcon,
  UsersThreeIcon,
} from "@phosphor-icons/react";
import { motion } from "motion/react";
import { useHeader } from "@/stores/header";
import { useClaimLetter, useProjectDashboard } from "@/actions/hooks/use-projects";
import type { ProjectDashboard } from "@/actions/projects";
import { Button } from "@/components/ui/button";
import { AtStakeHero } from "@/components/projects/at-stake-hero";
import { InsightCard } from "@/components/projects/insight-card";
import { ContractTree } from "@/components/projects/contract-tree";
import { AvenantsDialog, ClaimLetterDialog, FlaggedCddsDialog } from "@/components/projects/dialogs";
import { formatDA, formatDate, formatMDA, formatPct, inDays } from "@/components/projects/format";

export const Route = createFileRoute("/(app)/projects/$id")({
  component: RouteComponent,
});

// The API sends naive UTC datetimes; without a zone JS would read local time.
function asUtc(iso: string): string {
  return /(Z|[+-]\d\d:\d\d)$/.test(iso) ? iso : `${iso}Z`;
}

// Late-payment interest grows every second; the server's figure is the
// starting point and the daily rate per unpaid item carries it forward.
function useLiveInterest(dashboard: ProjectDashboard | undefined): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);
  if (!dashboard) return 0;
  const perDay = dashboard.unpaid.items.reduce(
    (sum, i) => sum + (i.days_late > 0 ? i.interest / i.days_late : 0),
    0
  );
  const elapsedDays = Math.max(0, now - new Date(asUtc(dashboard.computed_at)).getTime()) / 86_400_000;
  return dashboard.unpaid.interest + perDay * elapsedDays;
}

function RouteComponent() {
  const { id } = Route.useParams();
  const { data, isLoading, error, refetch } = useProjectDashboard(id);
  useHeader(data ? `Chantier ${data.project.reference}` : "Chantier");
  const liveInterest = useLiveInterest(data);

  if (isLoading) {
    return (
      <div className="flex justify-center py-24">
        <CircleNotchIcon className="size-8 animate-spin text-muted-foreground" />
      </div>
    );
  }
  if (error || !data) {
    return (
      <div className="p-6 border rounded-xl shadow-island bg-card text-center space-y-3">
        <p className="text-sm text-muted-foreground">Impossible de charger ce chantier.</p>
        <Button variant="outline" className="rounded-full" onClick={() => refetch()}>
          Réessayer
        </Button>
      </div>
    );
  }
  return <Dashboard dashboard={data} liveInterest={liveInterest} />;
}

function Dashboard({ dashboard, liveInterest }: { dashboard: ProjectDashboard; liveInterest: number }) {
  const { avenants, unpaid, cdds, guarantees, deadlines, project } = dashboard;
  const [dialog, setDialog] = useState<"cdds" | "avenants" | "letter" | null>(null);
  const claim = useClaimLetter(project.id);
  const flaggedRows = useMemo(
    () => dashboard.contracts.filter((c) => cdds.flagged_ids.includes(c.id)),
    [dashboard.contracts, cdds.flagged_ids]
  );
  const oldest = unpaid.items[0];
  const revision = deadlines.find((d) => d.kind === "price_revision");
  const publicContract = dashboard.contracts.find((c) => c.role === "public");
  const releaseDays = guarantees.next_release
    ? Math.ceil((new Date(guarantees.next_release).getTime() - Date.now()) / 86_400_000)
    : null;

  const cards = [
    <InsightCard
      key="unpaid"
      icon={CoinsIcon}
      tone="red"
      label="Impayés"
      headline={
        oldest ? (
          <>
            {project.client} vous doit {formatMDA(unpaid.total)} depuis {oldest.days_late} jours.
          </>
        ) : (
          "Aucune situation en retard de paiement."
        )
      }
      stake={
        oldest && (
          <>
            Chaque jour de retard vous rapporte des intérêts :{" "}
            <span className="font-semibold text-foreground tabular-nums">{formatDA(liveInterest)}</span> à ce jour.
          </>
        )
      }
      footnote={unpaid.law_ref}
      action={
        oldest && (
          <Button
            size="sm"
            className="rounded-full"
            onClick={() => {
              setDialog("letter");
              claim.mutate(oldest.obligation_id);
            }}
          >
            <FileTextIcon /> Générer la relance
          </Button>
        )
      }
    />,
    <InsightCard
      key="cdds"
      icon={UsersThreeIcon}
      tone={cdds.flagged ? "red" : "green"}
      label="Contrats de travail"
      headline={
        cdds.flagged
          ? `${cdds.flagged} contrats de travail sur ${cdds.total} peuvent être requalifiés en CDI.`
          : `Les ${cdds.total} contrats de travail ont un motif précis.`
      }
      stake={cdds.flagged ? `Risque : ${formatMDA(cdds.risk)} d'indemnités en cas de départ.` : undefined}
      footnote={cdds.law_ref}
      action={
        cdds.flagged > 0 && (
          <Button size="sm" variant="outline" className="rounded-full" onClick={() => setDialog("cdds")}>
            Voir les {cdds.flagged}
          </Button>
        )
      }
    />,
    <InsightCard
      key="avenants"
      icon={TrendUpIcon}
      tone={avenants.needs_review ? "red" : avenants.headroom < 0.05 ? "amber" : "blue"}
      label="Modifications"
      headline={`Le contrat a déjà grossi de ${formatPct(avenants.share)}.`}
      stake={
        avenants.needs_review
          ? "Le seuil est atteint : toute nouvelle modification passe devant une commission, comptez 1 à 2 mois de retard."
          : `Encore ${formatPct(avenants.headroom)} et toute modification devra passer devant une commission : comptez 1 à 2 mois de retard.`
      }
      footnote={avenants.law_ref}
      action={
        <Button size="sm" variant="outline" className="rounded-full" onClick={() => setDialog("avenants")}>
          Voir les avenants
        </Button>
      }
    >
      <div className="relative h-2 rounded-full bg-muted overflow-hidden" aria-hidden>
        <motion.div
          className={avenants.needs_review ? "h-full bg-red-500" : "h-full bg-amber-400"}
          initial={{ width: 0 }}
          animate={{ width: `${Math.min(100, (avenants.share / avenants.threshold) * 100)}%` }}
          transition={{ duration: 0.6 }}
        />
      </div>
      <p className="text-xs text-muted-foreground -mt-1">
        {formatPct(avenants.share)} sur {formatPct(avenants.threshold)} avant la commission
      </p>
    </InsightCard>,
    <InsightCard
      key="deadlines"
      icon={CalendarDotsIcon}
      tone="amber"
      label="Échéances"
      headline={
        revision
          ? `Révision des prix possible ${inDays(revision.days_left)}${
              revision.meta.index_change_pct ? ` : l'acier a pris ${revision.meta.index_change_pct} % depuis la signature.` : "."
            }`
          : "Prochaines échéances du chantier"
      }
      footnote={revision?.law_ref ?? undefined}
      action={
        publicContract && (
          <Button size="sm" variant="outline" className="rounded-full" asChild>
            <Link to="/contracts/$id" params={{ id: publicContract.id }}>
              Préparer la demande
            </Link>
          </Button>
        )
      }
    >
      <ul className="text-sm divide-y border rounded-lg">
        {deadlines.map((d) => (
          <li key={d.obligation_id} className="flex justify-between gap-3 px-3 py-1.5">
            <span className="truncate">{d.label}</span>
            <span className="shrink-0 text-muted-foreground tabular-nums">{formatDate(d.due_date)}</span>
          </li>
        ))}
      </ul>
    </InsightCard>,
    <InsightCard
      key="guarantees"
      icon={LockKeyIcon}
      tone="blue"
      label="Cautions"
      headline={`${formatMDA(guarantees.total)} de cautions bloquées chez le client.`}
      stake={
        guarantees.next_release && releaseDays !== null
          ? `Récupérables ${inDays(releaseDays)} (${formatDate(guarantees.next_release)}) : ${guarantees.release_label}.`
          : undefined
      }
      footnote={guarantees.law_ref}
      action={
        publicContract && (
          <Button size="sm" variant="outline" className="rounded-full" asChild>
            <Link to="/contracts/$id" params={{ id: publicContract.id }}>
              Voir le marché
            </Link>
          </Button>
        )
      }
    />,
  ];

  return (
    <div className="space-y-4 pb-8">
      <AtStakeHero dashboard={dashboard} liveInterest={liveInterest} />
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-6 gap-4">
        {cards.map((card, i) => (
          <motion.div
            key={card.key}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.25, delay: 0.05 * i }}
            className={`flex [&>article]:flex-1 ${i < 3 ? "xl:col-span-2" : "xl:col-span-3"}`}
          >
            {card}
          </motion.div>
        ))}
      </div>
      <ContractTree contracts={dashboard.contracts} />

      <FlaggedCddsDialog open={dialog === "cdds"} onOpenChange={(o) => setDialog(o ? "cdds" : null)} rows={flaggedRows} />
      <AvenantsDialog open={dialog === "avenants"} onOpenChange={(o) => setDialog(o ? "avenants" : null)} avenants={avenants} />
      <ClaimLetterDialog
        open={dialog === "letter"}
        onOpenChange={(o) => setDialog(o ? "letter" : null)}
        text={claim.data?.text}
        loading={claim.isPending}
      />
    </div>
  );
}

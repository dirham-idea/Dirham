import { Link, createFileRoute } from "@tanstack/react-router";
import { formatDistanceToNow } from "date-fns";
import { fr } from "date-fns/locale";
import { CaretRightIcon, MicrophoneIcon } from "@phosphor-icons/react";
import { useCaseCatalog, useCases } from "@/actions/hooks/use-legal-cases";
import type { LegalCase } from "@/actions/legal-cases";
import { Button } from "@/components/ui/button";
import { CaseStatusPill } from "@/components/lawyer/case-status";

export const Route = createFileRoute("/lawyer/")({
  component: CasesPage,
});

function CasesPage() {
  const cases = useCases();
  const catalog = useCaseCatalog();
  const typeLabel = (slug: string | null) =>
    catalog.data?.case_types.find((t) => t.slug === slug)?.label ?? "Type à choisir";

  return (
    <div className="flex flex-col gap-4 pt-2">
      <h1 className="font-title text-2xl font-bold text-balance">Dossiers</h1>

      {cases.isPending ? (
        <div className="flex flex-col gap-2" aria-busy>
          {[0, 1, 2].map((i) => (
            <div key={i} className="h-[76px] animate-pulse rounded-2xl bg-card" />
          ))}
        </div>
      ) : cases.isError ? (
        <div className="rounded-2xl bg-card p-4 text-sm">
          <p>Les dossiers n'ont pas pu être chargés.</p>
          <Button variant="outline" size="sm" className="mt-3" onClick={() => cases.refetch()}>
            Réessayer
          </Button>
        </div>
      ) : cases.data.length === 0 ? (
        <div className="flex flex-col items-center gap-3 rounded-2xl bg-card px-6 py-10 text-center">
          <span className="flex size-12 items-center justify-center rounded-full bg-primary/10 text-primary">
            <MicrophoneIcon weight="fill" className="size-6" />
          </span>
          <p className="font-semibold">Aucun dossier</p>
          <p className="max-w-64 text-sm text-pretty text-muted-foreground">
            Une affaire commence par l'écoute du client. Prenez vos notes ou dictez-les pendant l'entretien.
          </p>
          <Button asChild className="mt-1 h-11 px-6">
            <Link to="/lawyer/new">Nouvelle consultation</Link>
          </Button>
        </div>
      ) : (
        <ul className="flex flex-col gap-2">
          {cases.data.map((c) => (
            <CaseRow key={c.id} c={c} typeLabel={typeLabel(c.case_type)} />
          ))}
        </ul>
      )}
    </div>
  );
}

function CaseRow({ c, typeLabel }: { c: LegalCase; typeLabel: string }) {
  return (
    <li>
      <Link
        to="/lawyer/cases/$id"
        params={{ id: c.id }}
        className="flex items-center gap-3 rounded-2xl bg-card p-4 outline-none transition-colors active:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring/50"
      >
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <p dir="auto" className="truncate font-semibold">{c.client_name}</p>
            <CaseStatusPill c={c} />
          </div>
          <p className="mt-0.5 truncate text-sm text-muted-foreground">
            {typeLabel} · {formatDistanceToNow(new Date(c.updated_at), { addSuffix: true, locale: fr })}
          </p>
        </div>
        <CaretRightIcon className="size-4 shrink-0 text-muted-foreground" />
      </Link>
    </li>
  );
}

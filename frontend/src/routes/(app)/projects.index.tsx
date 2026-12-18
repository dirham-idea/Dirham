import { createFileRoute, Link } from "@tanstack/react-router";
import { CaretRightIcon, CircleNotchIcon, FolderSimpleIcon } from "@phosphor-icons/react";
import { useHeader } from "@/stores/header";
import { useProjects } from "@/actions/hooks/use-projects";
import { Button } from "@/components/ui/button";
import { formatMDA } from "@/components/projects/format";

export const Route = createFileRoute("/(app)/projects/" as any)({
  component: RouteComponent,
});

function RouteComponent() {
  useHeader("Dossiers");
  const { data, isLoading, error, refetch } = useProjects();

  return (
    <section className="border rounded-xl shadow-island bg-card overflow-hidden">
      {isLoading ? (
        <div className="flex justify-center py-16">
          <CircleNotchIcon className="size-6 animate-spin text-muted-foreground" />
        </div>
      ) : error ? (
        <div className="p-10 text-center space-y-3">
          <p className="text-sm text-muted-foreground">Impossible de charger les dossiers.</p>
          <Button variant="outline" className="rounded-full" onClick={() => refetch()}>
            Réessayer
          </Button>
        </div>
      ) : !data?.length ? (
        <p className="p-10 text-center text-sm text-muted-foreground">
          Aucun dossier pour l'instant. Un dossier regroupe un contrat principal et tous les contrats qui en découlent.
        </p>
      ) : (
        <ul className="divide-y">
          {data.map((p) => (
            <li key={p.id}>
              <Link
                to="/projects/$id"
                params={{ id: p.id }}
                className="flex items-center gap-4 px-5 py-4 hover:bg-muted/40 transition-colors"
              >
                <span className="size-10 rounded-full border shadow-island flex items-center justify-center shrink-0">
                  <FolderSimpleIcon className="size-5 text-orange-700" weight="bold" />
                </span>
                <div className="flex-1 min-w-0">
                  <p className="font-semibold truncate">{p.name}</p>
                  <p className="text-sm text-muted-foreground truncate">
                    Réf. {p.reference} · {p.client} · {formatMDA(p.contract_amount, 0)}
                  </p>
                </div>
                <CaretRightIcon className="size-4 text-muted-foreground" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

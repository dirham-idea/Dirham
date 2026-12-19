import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { useHeader } from "@/stores/header";
import { Link } from "@tanstack/react-router";
import { ArrowRightIcon, StackIcon } from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { draftingActions } from "@/actions/drafting";
import { TemplateCards } from "@/components/drafting/template-cards";
import { StartContractActions } from "@/components/dashboard/upload-section";

export const Route = createFileRoute("/(app)/contracts/create/")({
  component: RouteComponent,
});

function RouteComponent() {
  useHeader("New contract");
  const templates = useQuery({ queryKey: ["drafting", "templates"], queryFn: draftingActions.listTemplates });

  return (
    <div className="flex flex-col gap-8 max-w-5xl">
      <section className="flex flex-col gap-4">
        <div className="flex flex-col gap-1">
          <h2 className="text-lg font-semibold">Rédiger depuis un modèle de loi</h2>
          <p className="text-sm text-muted-foreground max-w-prose text-pretty">
            Chaque clause obligatoire est rédigée à partir de l'article qui l'exige, et vérifiée pendant la saisie. Le
            contrat est contrôlé dès sa création.
          </p>
        </div>
        {templates.isLoading ? (
          <div className="grid gap-4 md:grid-cols-2">
            {[0, 1].map((i) => (
              <div key={i} className="h-48 rounded-xl bg-muted animate-pulse" />
            ))}
          </div>
        ) : templates.isError ? (
          <div className="flex items-center gap-3">
            <p className="text-sm text-destructive">Impossible de charger les modèles.</p>
            <Button size="sm" variant="outline" onClick={() => templates.refetch()}>
              Réessayer
            </Button>
          </div>
        ) : (
          <TemplateCards templates={templates.data ?? []} />
        )}
      </section>

      <Link
        to="/contracts/create/batch"
        className="group flex items-center gap-4 p-5 bg-card border rounded-xl shadow-island transition-[border-color,transform] duration-300 hover:border-primary/40 hover:-translate-y-0.5 focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
      >
        <span className="size-12 shrink-0 rounded-2xl bg-primary/10 grid place-items-center">
          <StackIcon className="size-6" />
        </span>
        <span className="flex flex-col gap-0.5 flex-1 min-w-0">
          <span className="font-title text-lg font-bold leading-tight">Créer en lot depuis un fichier ou un CRM</span>
          <span className="text-sm text-muted-foreground text-pretty">
            Un CSV de 54 salariés ou une liste HubSpot devient 54 contrats rédigés et vérifiés, en une fois.
          </span>
        </span>
        <span className="inline-flex items-center gap-1.5 text-sm font-medium shrink-0">
          Importer
          <ArrowRightIcon className="size-4 transition-transform duration-300 group-hover:translate-x-0.5" />
        </span>
      </Link>

      <section className="flex flex-col gap-3">
        <h2 className="text-sm font-semibold text-muted-foreground">Autres façons de commencer</h2>
        <StartContractActions layout="grid" />
      </section>
    </div>
  );
}

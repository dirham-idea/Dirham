import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { useHeader } from "@/stores/header";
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

      <section className="flex flex-col gap-3">
        <h2 className="text-sm font-semibold text-muted-foreground">Autres façons de commencer</h2>
        <StartContractActions layout="grid" />
      </section>
    </div>
  );
}

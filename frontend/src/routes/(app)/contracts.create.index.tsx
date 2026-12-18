import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowRightIcon, KeyboardIcon, UploadSimpleIcon, type Icon as PhosphorIcon } from "@phosphor-icons/react";
import { useHeader } from "@/stores/header";
import { Button } from "@/components/ui/button";
import { draftingActions } from "@/actions/drafting";
import { TemplateCards } from "@/components/drafting/template-cards";

export const Route = createFileRoute("/(app)/contracts/create/")({
  component: RouteComponent,
});

function OtherWay({ to, icon: Icon, title, text }: { to: string; icon: PhosphorIcon; title: string; text: string }) {
  return (
    <Link
      to={to}
      className="group flex items-center gap-4 p-4 bg-card border rounded-xl shadow-island transition-colors duration-300 hover:border-primary/40 focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
    >
      <span className="size-10 shrink-0 rounded-full bg-muted grid place-items-center">
        <Icon className="size-5" />
      </span>
      <span className="flex flex-col min-w-0">
        <span className="text-sm font-semibold">{title}</span>
        <span className="text-xs text-muted-foreground truncate">{text}</span>
      </span>
      <ArrowRightIcon className="size-4 ml-auto text-muted-foreground transition-transform duration-300 group-hover:translate-x-0.5" />
    </Link>
  );
}

function RouteComponent() {
  useHeader("Nouveau contrat");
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
        <div className="grid gap-4 md:grid-cols-2">
          <OtherWay
            to="/contracts/create/upload"
            icon={UploadSimpleIcon}
            title="Importer un contrat"
            text="PDF ou Word : découpé en clauses puis analysé."
          />
          <OtherWay
            to="/contracts/create/write"
            icon={KeyboardIcon}
            title="Écrire librement"
            text="Partir d'une page blanche."
          />
        </div>
      </section>
    </div>
  );
}

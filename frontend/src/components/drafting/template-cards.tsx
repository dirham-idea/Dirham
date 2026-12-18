import { Link } from "@tanstack/react-router";
import { ArrowRightIcon, HandshakeIcon, HardHatIcon, ScalesIcon, type Icon as PhosphorIcon } from "@phosphor-icons/react";
import type { ContractTemplateSummary } from "@/actions/drafting";

const ICONS: Record<string, PhosphorIcon> = { Employment: HardHatIcon, Procurement: HandshakeIcon };

// "DZ-DP-15-247-art-144" -> "Décret 15-247"
function lawName(articleId: string) {
  const m = articleId.match(/^[A-Z]{2}-([A-Z]+)-(.+)-art-\d+$/);
  if (!m) return articleId;
  return `${m[1] === "LOI" ? "Loi" : "Décret"} ${m[2]}`;
}

export function TemplateCards({ templates }: { templates: ContractTemplateSummary[] }) {
  if (templates.length === 0) {
    return <p className="text-sm text-muted-foreground">Aucun modèle disponible.</p>;
  }
  return (
    <div className="grid gap-4 md:grid-cols-2">
      {templates.map((t) => {
        const Icon = ICONS[t.category] ?? ScalesIcon;
        const laws = [...new Set(t.elements.map((e) => lawName(e.article_id)))];
        return (
          <Link
            key={t.template_id}
            to="/contracts/create/draft"
            search={{ template: t.template_id }}
            className="group flex flex-col gap-5 p-6 bg-card border rounded-xl shadow-island transition-[border-color,transform] duration-300 hover:border-primary/40 hover:-translate-y-0.5 focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
          >
            <div className="flex items-start gap-4">
              <span className="size-12 shrink-0 rounded-2xl bg-primary/10 grid place-items-center">
                <Icon className="size-6 text-foreground" />
              </span>
              <div className="flex flex-col gap-1 min-w-0">
                <h3 className="font-title text-lg font-bold leading-tight">{t.title}</h3>
                {t.title_ar && (
                  <p dir="rtl" lang="ar" className="text-xs text-muted-foreground text-left">
                    {t.title_ar}
                  </p>
                )}
                {t.description && (
                  <p className="text-sm text-muted-foreground text-pretty mt-1">{t.description}</p>
                )}
              </div>
            </div>
            <div className="mt-auto flex items-end justify-between gap-4">
              <div className="flex flex-col gap-2">
                <p className="text-xs text-muted-foreground">
                  <span className="font-semibold text-foreground tabular-nums">{t.elements.length}</span> mentions
                  obligatoires vérifiées pendant la saisie
                </p>
                <div className="flex flex-wrap gap-1">
                  {laws.map((l) => (
                    <span
                      key={l}
                      className="inline-flex items-center gap-1 rounded-full bg-blue-500/10 text-blue-700 px-2 py-0.5 text-[11px] font-medium"
                    >
                      <ScalesIcon weight="bold" className="size-3" /> {l}
                    </span>
                  ))}
                </div>
              </div>
              <span className="inline-flex items-center gap-1.5 text-sm font-medium shrink-0">
                Rédiger
                <ArrowRightIcon className="size-4 transition-transform duration-300 group-hover:translate-x-0.5" />
              </span>
            </div>
          </Link>
        );
      })}
    </div>
  );
}

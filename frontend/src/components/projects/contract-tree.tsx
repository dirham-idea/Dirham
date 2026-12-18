import { useState } from "react";
import { Link } from "@tanstack/react-router";
import { CaretDownIcon, WarningCircleIcon } from "@phosphor-icons/react";
import type { ProjectContractRole, ProjectContractRow } from "@/actions/projects";
import { cn } from "@/lib/utils";

const groups: { role: ProjectContractRole; label: string; onlyIfAny?: boolean }[] = [
  // Dirham Lawyer: the documents pre-filled when a case was opened.
  { role: "case_document", label: "Documents du dossier", onlyIfAny: true },
  { role: "public", label: "Marché public" },
  { role: "subcontract", label: "Sous-traitances" },
  { role: "cdd", label: "Contrats de travail (CDD)" },
  { role: "order", label: "Commandes fournisseurs" },
];

export function ContractRowLink({ row }: { row: ProjectContractRow }) {
  return (
    <Link
      to="/contracts/$id"
      params={{ id: row.id }}
      className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm hover:bg-muted/50 transition-colors"
    >
      <div className="min-w-0">
        <p className="truncate font-medium">{row.name}</p>
        {row.top_finding && <p className="truncate text-xs text-red-600">{row.top_finding}</p>}
      </div>
      {row.compliance_score === null ? (
        // Never checked (e.g. a pre-filled draft): no verdict to show.
        <span className="shrink-0 rounded-full bg-gray-500/10 text-gray-700 px-2 py-0.5 text-xs font-medium">
          Non vérifié
        </span>
      ) : row.open_findings > 0 ? (
        <span className="shrink-0 inline-flex items-center gap-1 rounded-full bg-red-500/10 text-red-600 px-2 py-0.5 text-xs font-medium">
          <WarningCircleIcon className="size-3.5" weight="bold" /> À corriger
        </span>
      ) : (
        <span className="shrink-0 rounded-full bg-green-500/10 text-green-600 px-2 py-0.5 text-xs font-medium">
          Conforme
        </span>
      )}
    </Link>
  );
}

// Every contract the public contract spawned, grouped, each one a link
// into its L1 analysis.
export function ContractTree({ contracts }: { contracts: ProjectContractRow[] }) {
  const [open, setOpen] = useState<ProjectContractRole | null>(() =>
    contracts.some((c) => c.role === "case_document") ? "case_document" : "cdd",
  );

  return (
    <section className="border rounded-xl shadow-island bg-card overflow-hidden">
      <header className="px-5 py-4 border-b">
        <h3 className="text-lg font-semibold">Tous les contrats du chantier</h3>
        <p className="text-sm text-muted-foreground">
          {contracts.length} contrats, chacun vérifié par le même moteur.
        </p>
      </header>
      <ul className="divide-y">
        {groups.map((g) => {
          const rows = contracts.filter((c) => c.role === g.role);
          if (g.onlyIfAny && rows.length === 0) return null;
          const flagged = rows.filter((r) => r.open_findings > 0).length;
          const isOpen = open === g.role;
          return (
            <li key={g.role}>
              <button
                type="button"
                onClick={() => setOpen(isOpen ? null : g.role)}
                className="w-full flex items-center justify-between gap-3 px-5 py-3 text-sm hover:bg-muted/40"
                aria-expanded={isOpen}
              >
                <span className="font-medium">
                  {g.label} <span className="text-muted-foreground font-normal">· {rows.length}</span>
                </span>
                <span className="flex items-center gap-3">
                  {flagged > 0 && <span className="text-xs text-red-600">{flagged} à corriger</span>}
                  <CaretDownIcon className={cn("size-4 transition-transform", isOpen && "rotate-180")} />
                </span>
              </button>
              {isOpen && (
                <div className="max-h-80 overflow-y-auto divide-y bg-muted/20">
                  {[...rows]
                    .sort((a, b) => b.open_findings - a.open_findings)
                    .map((row) => (
                      <ContractRowLink key={row.id} row={row} />
                    ))}
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

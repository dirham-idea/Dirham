import type { LegalCase } from "@/actions/legal-cases";
import { cn } from "@/lib/utils";

// Business state (intake/opened) and the reading's state, kept apart: a
// failed reading is shown as such, never as "nothing found".
export function CaseStatusPill({ c }: { c: LegalCase }) {
  const [label, tint] =
    c.status === "opened"
      ? ["Ouvert", "bg-green-500/10 text-green-700"]
      : c.analysis.status === "running"
        ? ["Lecture…", "bg-blue-500/10 text-blue-700"]
        : c.analysis.status === "failed"
          ? ["Lecture échouée", "bg-orange-500/10 text-orange-700"]
          : ["Entretien", "bg-amber-500/10 text-amber-700"];
  return (
    <span className={cn("inline-flex shrink-0 items-center rounded-full px-2.5 py-1 text-xs font-medium", tint)}>
      {label}
    </span>
  );
}

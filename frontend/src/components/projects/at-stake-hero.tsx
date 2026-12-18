import { motion } from "motion/react";
import type { ProjectDashboard } from "@/actions/projects";
import { formatMDA } from "./format";

const parts = [
  { key: "unpaid", label: "Impayés", color: "bg-red-500" },
  { key: "interest", label: "Intérêts de retard", color: "bg-orange-400" },
  { key: "guarantees", label: "Cautions bloquées", color: "bg-amber-400" },
  { key: "cdd_risk", label: "Risque CDD", color: "bg-blue-500" },
] as const;

interface AtStakeHeroProps {
  dashboard: ProjectDashboard;
  liveInterest: number;
}

// The one number the jury reads first, then what it is made of.
export function AtStakeHero({ dashboard, liveInterest }: AtStakeHeroProps) {
  const values = { ...dashboard.at_stake, interest: liveInterest };
  const total = values.unpaid + values.interest + values.guarantees + values.cdd_risk;
  const { project } = dashboard;

  return (
    <section className="p-6 border rounded-xl shadow-island bg-card flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm text-muted-foreground">
            {project.name} · Marché {project.reference} · {project.client}
          </p>
          <h2 className="font-title text-4xl font-bold leading-tight mt-1">
            <motion.span
              key={Math.round(total / 100_000)}
              initial={{ opacity: 0.4 }}
              animate={{ opacity: 1 }}
              className="tabular-nums"
            >
              {formatMDA(total)}
            </motion.span>{" "}
            <span className="text-muted-foreground font-semibold">en jeu sur ce chantier</span>
          </h2>
        </div>
        <p className="text-sm text-muted-foreground">
          Marché initial : {formatMDA(project.contract_amount, 0)}
        </p>
      </div>

      <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-muted" aria-hidden>
        {parts.map((p) => (
          <motion.div
            key={p.key}
            className={p.color}
            initial={{ width: 0 }}
            animate={{ width: `${total ? (values[p.key] / total) * 100 : 0}%` }}
            transition={{ duration: 0.6, ease: "easeOut" }}
          />
        ))}
      </div>

      <dl className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {parts.map((p) => (
          <div key={p.key} className="flex items-start gap-2">
            <span className={`mt-1.5 size-2.5 rounded-full shrink-0 ${p.color}`} aria-hidden />
            <div>
              <dt className="text-xs text-muted-foreground">{p.label}</dt>
              <dd className="text-lg font-semibold tabular-nums">{formatMDA(values[p.key])}</dd>
            </div>
          </div>
        ))}
      </dl>
    </section>
  );
}

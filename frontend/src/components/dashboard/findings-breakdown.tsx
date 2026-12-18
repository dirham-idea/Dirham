import { useId } from "react";
import { motion, useReducedMotion } from "motion/react";
import { humanize } from "@/lib/format";
import type { SeverityCounts } from "@/lib/contract-analytics";

// Severity hues follow DESIGN.md (critical red, high orange, medium yellow,
// low blue, info gray). Each row also carries its name and count, so the
// colour is never the only cue.
const LEVELS: { key: keyof SeverityCounts; label: string; bar: string }[] = [
  { key: "critical", label: "Critical", bar: "bg-red-600" },
  { key: "high", label: "High", bar: "bg-orange-500" },
  { key: "medium", label: "Medium", bar: "bg-yellow-400" },
  { key: "low", label: "Low", bar: "bg-blue-500" },
  { key: "info", label: "Information", bar: "bg-zinc-400" },
];

interface Props {
  severity: SeverityCounts;
  checkedContracts: number;
  domains: { domain: string; count: number }[];
}

export function FindingsBreakdown({ severity, checkedContracts, domains }: Props) {
  const uid = useId();
  const reduce = useReducedMotion();
  const total = LEVELS.reduce((n, l) => n + severity[l.key], 0);
  const topDomains = domains.slice(0, 5);
  const domainMax = Math.max(1, ...topDomains.map((d) => d.count));

  return (
    <section aria-labelledby={`${uid}-title`} className="p-6 border rounded-xl shadow-island bg-card">
      <h2 id={`${uid}-title`} className="text-lg font-semibold font-title">
        Findings
      </h2>
      <p className="text-sm text-muted-foreground">
        {checkedContracts === 0
          ? "No contract has been checked yet."
          : `From the latest check of ${checkedContracts} ${checkedContracts === 1 ? "contract" : "contracts"}`}
      </p>

      {total === 0 ? (
        <p className="mt-6 rounded-lg bg-muted/50 px-4 py-6 text-center text-sm text-muted-foreground">
          {checkedContracts === 0
            ? "Findings appear here once a compliance check has run."
            : "The checks found nothing to report."}
        </p>
      ) : (
        <>
          <div aria-hidden className="mt-5 flex h-2.5 overflow-hidden rounded-full bg-muted">
            {LEVELS.map((l, i) =>
              severity[l.key] ? (
                <motion.span
                  key={l.key}
                  className={`${l.bar} h-full border-e-2 border-card last:border-e-0`}
                  initial={reduce ? false : { flexGrow: 0 }}
                  animate={{ flexGrow: severity[l.key] }}
                  transition={{ duration: reduce ? 0 : 0.6, ease: [0.16, 1, 0.3, 1], delay: reduce ? 0 : i * 0.05 }}
                  style={{ flexBasis: 0 }}
                />
              ) : null,
            )}
          </div>

          <dl className="mt-4 divide-y">
            {LEVELS.map((l) => {
              const n = severity[l.key];
              return (
                <div key={l.key} className="flex items-center gap-3 py-2 text-sm">
                  <span aria-hidden className={`size-2.5 shrink-0 rounded-sm ${l.bar}`} />
                  <dt className="flex-1">{l.label}</dt>
                  <dd className="tabular-nums font-medium">{n}</dd>
                  <dd className="w-11 text-end tabular-nums text-muted-foreground">
                    {Math.round((n / total) * 100)}%
                  </dd>
                </div>
              );
            })}
          </dl>

          {topDomains.length > 0 && (
            <>
              <h3 className="mt-6 text-sm font-semibold">Most flagged areas</h3>
              <ol className="mt-2 space-y-2.5">
                {topDomains.map((d) => (
                  <li key={d.domain} className="text-sm">
                    <div className="flex justify-between gap-3">
                      <span>{humanize(d.domain)}</span>
                      <span className="tabular-nums text-muted-foreground">
                        {d.count} {d.count === 1 ? "finding" : "findings"}
                      </span>
                    </div>
                    <div aria-hidden className="mt-1 h-1.5 rounded-full bg-muted">
                      <motion.div
                        className="h-full rounded-full bg-foreground/70"
                        initial={reduce ? false : { scaleX: 0 }}
                        animate={{ scaleX: d.count / domainMax }}
                        transition={{ duration: reduce ? 0 : 0.6, ease: [0.16, 1, 0.3, 1] }}
                        style={{ originX: 0 }}
                      />
                    </div>
                  </li>
                ))}
              </ol>
            </>
          )}
        </>
      )}
    </section>
  );
}

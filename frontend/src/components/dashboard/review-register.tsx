import { useId } from "react";
import { Link } from "@tanstack/react-router";
import { motion, useReducedMotion } from "motion/react";
import { cn } from "@/lib/utils";
import type { Pipeline } from "@/lib/contract-analytics";

// The dashboard's one bold element: every contract, placed on the path a
// contract takes. Stages are left to right in that order, each segment is as
// wide as its share, and each opens the list filtered to exactly those
// contracts. Orange marks the only stage that waits on a person.

interface Stage {
  key: keyof Pipeline;
  label: string;
  hint: string;
  search: { step?: string; treatment?: string };
  bar: string;
  ink: string;
}

const STAGES: Stage[] = [
  {
    key: "notChecked",
    label: "Not yet checked",
    hint: "Waiting for, or running, the compliance check",
    search: { step: "pending", treatment: "untreated" },
    bar: "bg-zinc-300",
    ink: "text-foreground",
  },
  {
    key: "readyForReview",
    label: "Ready for review",
    hint: "Checked, waiting for a decision",
    search: { step: "pending", treatment: "treated" },
    bar: "bg-primary",
    ink: "text-orange-700",
  },
  {
    key: "closed",
    label: "Approved or signed",
    hint: "Decided and in force",
    search: { step: "completed" },
    bar: "bg-green-700",
    ink: "text-green-700",
  },
  {
    key: "rejected",
    label: "Rejected",
    hint: "Decided against",
    search: { step: "discarded" },
    bar: "bg-zinc-500",
    ink: "text-foreground",
  },
];

export function ReviewRegister({ pipeline, total }: { pipeline: Pipeline; total: number }) {
  const uid = useId();
  const reduce = useReducedMotion();

  return (
    <section aria-labelledby={`${uid}-title`} className="rounded-xl border bg-card shadow-island">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 px-6 pt-5">
        <h2 id={`${uid}-title`} className="text-base font-semibold font-title">
          Where your contracts stand
        </h2>
        <Link
          to="/contracts"
          className="text-sm text-zinc-600 hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-orange-700 rounded-sm"
        >
          <span className="font-title text-foreground font-semibold tabular-nums">{total}</span>{" "}
          {total === 1 ? "contract" : "contracts"} in all
        </Link>
      </div>

      {/* Proportional strip. Decorative: the figures below carry the same data. */}
      <div aria-hidden className="mx-6 mt-4 flex h-2 gap-0.5 overflow-hidden rounded-full bg-muted">
        {total > 0 &&
          STAGES.map((s, i) =>
            pipeline[s.key] > 0 ? (
              <motion.span
                key={s.key}
                className={cn("h-full first:rounded-s-full last:rounded-e-full", s.bar)}
                style={{ flexBasis: 0 }}
                initial={reduce ? false : { flexGrow: 0 }}
                animate={{ flexGrow: pipeline[s.key] }}
                transition={{ duration: reduce ? 0 : 0.7, ease: [0.16, 1, 0.3, 1], delay: reduce ? 0 : 0.1 + i * 0.06 }}
              />
            ) : null,
          )}
      </div>

      <ol className="mt-2 grid grid-cols-2 lg:grid-cols-4">
        {STAGES.map((s, i) => {
          const n = pipeline[s.key];
          const share = total ? Math.round((n / total) * 100) : 0;
          return (
            <li
              key={s.key}
              className={cn(
                "border-t lg:border-t-0",
                i % 2 === 1 && "border-s",
                i > 0 && "lg:border-s",
              )}
            >
              <Link
                to="/contracts"
                search={s.search as never}
                className="group block h-full px-6 py-4 transition-colors hover:bg-muted/40 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-orange-700 last:rounded-be-xl"
              >
                <span className="flex items-center gap-2 text-sm text-zinc-600">
                  <span aria-hidden className={cn("size-2 rounded-full", s.bar)} />
                  {s.label}
                </span>
                <span className="mt-1.5 flex items-baseline gap-2">
                  <span className={cn("font-title text-3xl font-semibold tabular-nums tracking-tight", n > 0 && s.ink)}>
                    {n}
                  </span>
                  {total > 0 && <span className="text-sm text-zinc-600 tabular-nums">{share}%</span>}
                </span>
                <span className="mt-1 block text-xs text-zinc-600 group-hover:text-foreground">{s.hint}</span>
              </Link>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

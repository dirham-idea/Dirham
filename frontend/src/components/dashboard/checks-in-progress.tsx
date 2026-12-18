import { useId } from "react";
import { Link } from "@tanstack/react-router";
import { motion, useReducedMotion } from "motion/react";
import type { ContractDocument } from "@/actions/contracts";
import { useTreatmentStatus } from "@/actions/hooks/use-contracts";

// Contracts being read or checked right now, with the job's own progress and
// stage message (the list endpoint has no job, so each row polls its own
// treatment status). Shown only while something runs.

export function isRunning(c: ContractDocument): boolean {
  const job = c.active_job;
  if (job && (job.status === "pending" || job.status === "running")) return true;
  return c.extraction?.status === "running" || c.compliance?.status === "running";
}

function describe(c: ContractDocument): { stage: string; progress: number | null } {
  const job = c.active_job;
  const stage =
    job?.stage_message ||
    (job?.job_type === "extract_clauses" || c.extraction?.status === "running"
      ? "Reading the clauses"
      : "Checking against your policies and the law");
  const progress = job && Number.isFinite(job.progress) ? Math.max(0, Math.min(100, job.progress)) : null;
  return { stage: job?.status === "pending" ? "Queued, starts shortly" : stage, progress };
}

export function ChecksInProgress({ contracts }: { contracts: ContractDocument[] }) {
  const uid = useId();
  if (contracts.length === 0) return null;

  return (
    <section aria-labelledby={`${uid}-title`} className="rounded-xl border bg-card px-6 py-5 shadow-island">
      <h2 id={`${uid}-title`} className="text-base font-semibold font-title">
        In progress
      </h2>
      <p className="text-sm text-zinc-600">Updates by itself. Results appear here when each one finishes.</p>
      <ul className="mt-3 space-y-4">
        {contracts.map((c) => (
          <Row key={c._id} contract={c} />
        ))}
      </ul>
    </section>
  );
}

function Row({ contract }: { contract: ContractDocument }) {
  const reduce = useReducedMotion();
  const { data: live } = useTreatmentStatus(contract._id, { refetchInterval: 3000 });
  const c = live ? { ...contract, extraction: live.extraction, compliance: live.compliance, active_job: live.active_job } : contract;
  const { stage, progress } = describe(c);
  return (
    <li>
      <Link
        to="/contracts/$id"
        params={{ id: c._id }}
        className="block rounded-md -mx-2 px-2 py-1.5 hover:bg-muted/50 focus-visible:outline-2 focus-visible:outline-orange-700"
      >
        <span className="flex items-baseline justify-between gap-3 text-sm">
          <span dir="auto" className="truncate font-medium">
            {c.file_name}
          </span>
          {progress !== null && <span className="tabular-nums text-zinc-600">{Math.round(progress)}%</span>}
        </span>
        <span className="block text-xs text-zinc-600">{stage}</span>
        <span
          role="progressbar"
          aria-label={`${c.file_name}: ${stage}`}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={progress ?? undefined}
          className="mt-2 block h-1.5 overflow-hidden rounded-full bg-muted"
        >
          {progress !== null ? (
            <motion.span
              className="block h-full rounded-full bg-primary"
              initial={false}
              animate={{ scaleX: progress / 100 }}
              transition={{ duration: reduce ? 0 : 0.5, ease: [0.16, 1, 0.3, 1] }}
              style={{ originX: 0 }}
            />
          ) : (
            // No figure from the job: an honest "working", not a fake percentage.
            <span className="block h-full w-1/3 rounded-full bg-primary/70 motion-safe:animate-[indeterminate_1.4s_ease-in-out_infinite]" />
          )}
        </span>
      </Link>
    </li>
  );
}

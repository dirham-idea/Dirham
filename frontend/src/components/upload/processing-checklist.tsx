import { motion } from "motion/react";
import { CheckIcon, CircleNotchIcon } from "@phosphor-icons/react";
import { cn } from "@/lib/utils";

export interface ChecklistStep {
  threshold: number;
  label: string;
}

interface ProcessingChecklistProps {
  steps: ChecklistStep[];
  progress: number;
}

// Each item lights up as real backend progress crosses its threshold — these
// thresholds match the exact stage_message values the job reports (see
// backend/app/services/jobs.py), so this isn't a decorative fake sequence,
// it's the real pipeline broken into named steps.
export function ProcessingChecklist({ steps, progress }: ProcessingChecklistProps) {
  const activeIndex = steps.reduce(
    (acc, step, i) => (progress >= step.threshold ? i : acc),
    0
  );

  return (
    <div className="w-full space-y-2.5 text-left">
      {steps.map((step, i) => {
        const isDone = progress >= 100 || i < activeIndex;
        const isActive = i === activeIndex && progress < 100;

        return (
          <div key={step.label} className="flex items-center gap-3">
            <div
              className={cn(
                "flex size-5 shrink-0 items-center justify-center rounded-full border transition-colors",
                isDone
                  ? "border-primary bg-primary"
                  : isActive
                  ? "border-primary"
                  : "border-border"
              )}
            >
              {isDone ? (
                <motion.div initial={{ scale: 0 }} animate={{ scale: 1 }}>
                  <CheckIcon className="size-3 text-primary-foreground" weight="bold" />
                </motion.div>
              ) : isActive ? (
                <CircleNotchIcon className="size-3 text-primary animate-spin" />
              ) : null}
            </div>
            <span
              className={cn(
                "text-sm transition-colors",
                isDone || isActive ? "text-foreground" : "text-muted-foreground"
              )}
            >
              {step.label}
            </span>
          </div>
        );
      })}
    </div>
  );
}

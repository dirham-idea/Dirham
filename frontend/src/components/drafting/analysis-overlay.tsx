import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { CheckIcon, CircleNotchIcon, SparkleIcon } from "@phosphor-icons/react";
import { cn } from "@/lib/utils";

export interface AnalysisStep {
  label: string;
  detail?: string;
}

/** A paced walk through the checks that run on creation, so the audience
 * can follow what is being verified. The steps advance on a timer; the
 * caller decides when the whole thing is done (`finished`). */
export function AnalysisOverlay({
  open,
  steps,
  stepMs,
  finished,
}: {
  open: boolean;
  steps: AnalysisStep[];
  stepMs: number;
  finished: boolean;
}) {
  const [current, setCurrent] = useState(0);
  useEffect(() => {
    if (!open) {
      setCurrent(0);
      return;
    }
    const id = setInterval(() => setCurrent((c) => Math.min(c + 1, steps.length - 1)), stepMs);
    return () => clearInterval(id);
  }, [open, steps.length, stepMs]);
  const done = (i: number) => i < current || (finished && i === steps.length - 1);
  const progress = finished ? 100 : Math.round(((current + 0.5) / steps.length) * 100);

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-50 grid place-items-center bg-background/70 backdrop-blur-sm"
          role="status"
          aria-live="polite"
        >
          <motion.div
            initial={{ y: 12, scale: 0.98 }}
            animate={{ y: 0, scale: 1 }}
            transition={{ type: "spring", stiffness: 260, damping: 24 }}
            className="w-[28rem] bg-card border rounded-xl shadow-island p-6 flex flex-col gap-5"
          >
            <div className="flex items-center gap-3">
              <span className="size-10 rounded-2xl bg-primary/10 grid place-items-center">
                <SparkleIcon weight="fill" className="size-5 text-foreground" />
              </span>
              <div>
                <p className="font-title font-bold leading-tight">Analyse du contrat</p>
                <p className="text-xs text-muted-foreground">Vérification clause par clause contre la loi</p>
              </div>
            </div>
            <ol className="flex flex-col gap-2.5">
              {steps.map((s, i) => (
                <li
                  key={s.label}
                  className={cn(
                    "flex items-start gap-2.5 text-sm transition-opacity duration-300",
                    i > current && "opacity-40",
                  )}
                >
                  <span className="size-5 mt-px shrink-0 grid place-items-center">
                    {done(i) ? (
                      <CheckIcon weight="bold" className="size-4 text-green-700" />
                    ) : i === current ? (
                      <CircleNotchIcon className="size-4 animate-spin" />
                    ) : (
                      <span className="size-1.5 rounded-full bg-muted-foreground/40" />
                    )}
                  </span>
                  <span className="flex flex-col">
                    <span className={cn(i === current && !finished && "font-medium")}>{s.label}</span>
                    {s.detail && <span className="text-xs text-muted-foreground">{s.detail}</span>}
                  </span>
                </li>
              ))}
            </ol>
            <div className="h-1.5 rounded-full bg-muted overflow-hidden">
              <motion.div
                className="h-full bg-primary rounded-full"
                animate={{ width: `${progress}%` }}
                transition={{ duration: 0.6, ease: "easeOut" }}
              />
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

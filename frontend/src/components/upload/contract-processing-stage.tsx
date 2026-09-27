import { motion, AnimatePresence } from "motion/react";
import { type Icon as PhosphorIcon } from "@phosphor-icons/react";
import { type ReactNode, useEffect, useState } from "react";
import { ScanningDocument } from "./scanning-document";
import { ProcessingChecklist, type ChecklistStep } from "./processing-checklist";

interface UploadProcessingStageProps {
  icon: PhosphorIcon;
  title: string;
  progress: number;
  checklist: ChecklistStep[];
  tips: string[];
  children?: ReactNode;
}

export default function UploadProcessingStage({
  icon,
  title,
  progress,
  checklist,
  tips,
  children,
}: UploadProcessingStageProps) {
  const [tipIndex, setTipIndex] = useState(0);

  useEffect(() => {
    if (tips.length < 2) return;
    const id = setInterval(() => setTipIndex((i) => (i + 1) % tips.length), 4000);
    return () => clearInterval(id);
  }, [tips.length]);

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      className="flex items-start justify-center pt-6"
    >
      <div className="relative w-full max-w-2xl overflow-hidden rounded-2xl border bg-card px-10 py-10 shadow-island">
        <div
          aria-hidden
          className="absolute inset-x-0 top-0 h-48 bg-[radial-gradient(ellipse_60%_100%_at_50%_0%,color-mix(in_oklch,var(--primary)_10%,transparent),transparent)]"
        />

        <div className="relative grid gap-8 sm:grid-cols-[auto_1fr] sm:items-center">
          <ScanningDocument badgeIcon={icon} />

          <div className="text-center sm:text-left">
            <h2 className="font-title text-2xl font-bold">{title}</h2>
            <div className="mt-1 h-5">
              <AnimatePresence mode="wait">
                <motion.p
                  key={tipIndex}
                  initial={{ opacity: 0, y: 4 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -4 }}
                  transition={{ duration: 0.3 }}
                  className="text-sm text-muted-foreground"
                >
                  {tips[tipIndex]}
                </motion.p>
              </AnimatePresence>
            </div>
          </div>
        </div>

        <div className="relative mt-8 flex justify-center sm:justify-start">
          <ProcessingChecklist steps={checklist} progress={progress} />
        </div>

        <div className="relative mt-8 h-1.5 w-full overflow-hidden rounded-full bg-muted">
          <motion.div
            className="h-full rounded-full bg-linear-to-r from-primary to-secondary"
            initial={{ width: 0 }}
            animate={{ width: `${progress}%` }}
            transition={{ duration: 0.3 }}
          />
        </div>

        {children && <div className="relative mt-6">{children}</div>}
      </div>
    </motion.div>
  );
}

import { motion } from "motion/react";
import { CheckIcon, type Icon as PhosphorIcon } from "@phosphor-icons/react";
import { cn } from "@/lib/utils";

interface Step {
  id: string;
  label: string;
  icon: PhosphorIcon;
}

interface UploadProgressStepsProps {
  steps: Step[];
  currentStep: string;
  progress: number;
}

export default function UploadProgressSteps({
  steps,
  currentStep,
  progress,
}: UploadProgressStepsProps) {
  const currentIndex = steps.findIndex((s) => s.id === currentStep);
  // Overall fill of the connecting track: each completed step is a full
  // segment, the active step contributes its own in-progress fraction.
  const trackPercent =
    ((currentIndex + progress / 100) / (steps.length - 1)) * 100;

  return (
    <motion.div
      initial={{ opacity: 0, y: -20 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -20 }}
      className="mb-10"
    >
      <div className="relative flex items-start justify-between">
        {/* Continuous track spanning the full row, sitting behind the icons.
            A single element (not per-gap segments) so the fill reads as one
            connected pipeline rather than isolated floating dots. */}
        <div className="absolute left-6 right-6 top-6 h-0.5 bg-border" />
        <motion.div
          className="absolute left-6 top-6 h-0.5 bg-linear-to-r from-primary to-secondary"
          initial={false}
          animate={{
            width: `calc((100% - 3rem) * ${Math.min(Math.max(trackPercent, 0), 100) / 100})`,
          }}
          transition={{ duration: 0.4, ease: "easeOut" }}
        />

        {steps.map((step, index) => {
          const isActive = currentStep === step.id;
          const isCompleted = index < currentIndex;
          const StepIcon = step.icon;

          return (
            <div key={step.id} className="relative z-10 flex flex-col items-center gap-2 flex-1">
              <div className="relative">
                {isActive && (
                  <motion.div
                    className="absolute inset-0 rounded-full bg-primary/25"
                    animate={{ scale: [1, 1.4, 1], opacity: [0.5, 0, 0.5] }}
                    transition={{ duration: 2, repeat: Infinity, ease: "easeInOut" }}
                  />
                )}
                <div
                  className={cn(
                    "relative size-12 rounded-full flex items-center justify-center border-2 transition-colors duration-300",
                    isCompleted
                      ? "bg-primary border-primary"
                      : isActive
                      ? "bg-card border-primary ring-4 ring-primary/10"
                      : "bg-card border-border"
                  )}
                >
                  {isCompleted ? (
                    <motion.div
                      initial={{ scale: 0 }}
                      animate={{ scale: 1 }}
                      transition={{ type: "spring", stiffness: 400, damping: 20 }}
                    >
                      <CheckIcon className="size-5 text-primary-foreground" weight="bold" />
                    </motion.div>
                  ) : (
                    <StepIcon
                      className={cn(
                        "size-5",
                        isActive ? "text-primary" : "text-muted-foreground"
                      )}
                    />
                  )}
                </div>
              </div>

              <span
                className={cn(
                  "text-sm font-medium text-center transition-colors",
                  isCompleted || isActive ? "text-foreground" : "text-muted-foreground"
                )}
              >
                {step.label}
              </span>
            </div>
          );
        })}
      </div>
    </motion.div>
  );
}

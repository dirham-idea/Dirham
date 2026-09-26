import { UploadSimple, Sparkle, ShieldCheck, CheckCircle, type Icon } from "@phosphor-icons/react";
import { motion } from "motion/react";
import { Fragment } from "react";
import { fadeUp, viewport } from "./motion-variants";

type Step = {
  title: string;
  description: string;
  icon: Icon;
  stepNumber: number;
};

const ACTIVE_COLOR = "#ff9500";
const IDLE_COLOR = "#e5e7eb";
const STEP_DELAY = 0.6;

function HowItWorks() {
  const steps: Step[] = [
    {
      stepNumber: 1,
      title: "Upload Contract",
      description: "Upload a PDF or DOCX. OCR extracts the text instantly.",
      icon: UploadSimple,
    },
    {
      stepNumber: 2,
      title: "AI Analysis",
      description: "AI extracts key data, flags risks, checks compliance.",
      icon: Sparkle,
    },
    {
      stepNumber: 3,
      title: "Secure Storage",
      description: "Hash stored as an immutable, versioned record.",
      icon: ShieldCheck,
    },
    {
      stepNumber: 4,
      title: "Review & Collaborate",
      description: "AI chat, clause regeneration, full audit trail.",
      icon: CheckCircle,
    },
  ];

  return (
    <div
      id="how-it-works"
      className="w-full flex flex-col items-center justify-center gap-4 py-20 px-4 scroll-mt-24"
    >
      <motion.div
        initial="hidden"
        whileInView="visible"
        viewport={viewport}
        variants={fadeUp}
        className="text-center space-y-4 max-w-3xl mb-14"
      >
        <h2 className="text-5xl font-extrabold">How It Works</h2>
        <p className="text-xl text-[#6B7280]">
          From upload to approval in four simple steps — powered by advanced AI technology
        </p>
      </motion.div>

      <div className="w-full max-w-5xl overflow-x-auto">
        <div className="min-w-[700px] md:min-w-0 flex items-start">
          {steps.map((step, i) => (
            <Fragment key={step.stepNumber}>
              <StepNode step={step} delay={i * STEP_DELAY} />
              {i < steps.length - 1 && <Connector delay={i * STEP_DELAY + STEP_DELAY * 0.5} />}
            </Fragment>
          ))}
        </div>
      </div>
    </div>
  );
}

function StepNode({ step, delay }: { step: Step; delay: number }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={viewport}
      transition={{ duration: 0.4, delay, ease: "easeOut" }}
      className="flex flex-col items-center gap-3 w-36 shrink-0 text-center"
    >
      <motion.div
        initial={{ backgroundColor: IDLE_COLOR, color: "#9ca3af" }}
        whileInView={{ backgroundColor: ACTIVE_COLOR, color: "#ffffff" }}
        viewport={viewport}
        transition={{ duration: 0.35, delay: delay + STEP_DELAY * 0.5, ease: "easeOut" }}
        className="size-14 rounded-2xl border border-gray-200 flex items-center justify-center"
      >
        <step.icon size={24} weight="duotone" />
      </motion.div>
      <div>
        <div className="text-[11px] font-bold tracking-wide text-gray-400">
          STEP {step.stepNumber}
        </div>
        <div className="text-sm font-extrabold mt-0.5">{step.title}</div>
        <p className="text-xs text-[#6B7280] mt-1 leading-snug">{step.description}</p>
      </div>
    </motion.div>
  );
}

function Connector({ delay }: { delay: number }) {
  return (
    <div className="flex-1 flex items-center justify-center min-w-[36px]" style={{ height: 56 }}>
      <svg width="100%" height="16" viewBox="0 0 100 16" className="overflow-visible">
        <line x1="0" y1="8" x2="88" y2="8" stroke={IDLE_COLOR} strokeWidth="2" strokeLinecap="round" />
        <motion.line
          x1="0"
          y1="8"
          x2="88"
          y2="8"
          stroke={ACTIVE_COLOR}
          strokeWidth="2"
          strokeLinecap="round"
          initial={{ pathLength: 0 }}
          whileInView={{ pathLength: 1 }}
          viewport={viewport}
          transition={{ duration: 0.45, delay, ease: "easeOut" }}
        />
        <motion.polygon
          points="82,2 92,8 82,14"
          initial={{ opacity: 0 }}
          whileInView={{ opacity: 1 }}
          viewport={viewport}
          transition={{ duration: 0.15, delay: delay + 0.45 }}
          fill={ACTIVE_COLOR}
        />
      </svg>
    </div>
  );
}

export default HowItWorks;

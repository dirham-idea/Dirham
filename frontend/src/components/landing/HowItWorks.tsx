import { UploadSimple, Sparkle, ShieldCheck, CheckCircle, CaretRight, type Icon } from "@phosphor-icons/react";
import { motion, useScroll, useTransform } from "motion/react";
import { useRef } from "react";
import { fadeUp, stagger, viewport } from "./motion-variants";

type Step = {
  title: string;
  description: string;
  icon: Icon;
  stepNumber: number;
};

function HowItWorks() {
  const steps: Step[] = [
    {
      stepNumber: 1,
      title: "Upload Contract",
      description:
        "Upload PDF or DOCX contracts. Our OCR technology instantly extracts text and prepares it for AI analysis.",
      icon: UploadSimple,
    },
    {
      stepNumber: 2,
      title: "AI Analysis",
      description:
        "AI extracts key data, identifies risks, checks policy compliance, and highlights missing clauses automatically.",
      icon: Sparkle,
    },
    {
      stepNumber: 3,
      title: "Secure Storage",
      description:
        "Contract hash is stored securely, creating an immutable record with version history and proof of authenticity.",
      icon: ShieldCheck,
    },
    {
      stepNumber: 4,
      title: "Review & Collaborate",
      description:
        "Use AI chat for Q&A, regenerate risky clauses, and manage approvals with complete audit trail and compliance tracking.",
      icon: CheckCircle,
    },
  ];

  const sectionRef = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({
    target: sectionRef,
    offset: ["start 0.8", "end 0.5"],
  });
  const progressScale = useTransform(scrollYProgress, [0, 1], [0, 1]);

  return (
    <div
      id="how-it-works"
      ref={sectionRef}
      className="w-full flex flex-col items-center justify-center gap-12 py-20 px-4 scroll-mt-24"
    >
      <motion.div
        initial="hidden"
        whileInView="visible"
        viewport={viewport}
        variants={fadeUp}
        className="text-center space-y-4 max-w-3xl"
      >
        <h2 className="text-5xl font-extrabold">How It Works</h2>
        <p className="text-xl text-[#6B7280]">
          From upload to approval in four simple steps — powered by advanced AI technology
        </p>
      </motion.div>

      <motion.div
        initial="hidden"
        whileInView="visible"
        viewport={viewport}
        variants={fadeUp}
        className="relative h-1 w-full max-w-xs rounded-full bg-gray-200 overflow-hidden"
      >
        <motion.div
          style={{ scaleX: progressScale }}
          className="absolute inset-0 bg-primary origin-left"
        />
      </motion.div>

      <motion.div
        initial="hidden"
        whileInView="visible"
        viewport={viewport}
        variants={stagger}
        className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-6 w-full max-w-7xl"
      >
        {steps.map((step, i) => (
          <motion.div
            key={step.stepNumber}
            variants={fadeUp}
            className="relative flex flex-col gap-4 rounded-2xl border border-gray-200 bg-white p-6"
          >
            <div className="flex items-center justify-between">
              <div className="size-11 rounded-lg bg-primary text-white flex items-center justify-center">
                <step.icon size={22} weight="duotone" />
              </div>
              <span className="text-3xl font-black text-gray-100 tabular-nums">
                {String(step.stepNumber).padStart(2, "0")}
              </span>
            </div>
            <div>
              <h3 className="text-lg font-extrabold">{step.title}</h3>
              <p className="text-sm text-[#6B7280] mt-1">{step.description}</p>
            </div>

            {i < steps.length - 1 && (
              <div className="hidden md:flex absolute top-1/2 -right-4 z-10 -translate-y-1/2 size-8 rounded-full bg-gray-50 border border-gray-200 items-center justify-center text-gray-300">
                <CaretRight size={16} weight="bold" />
              </div>
            )}
          </motion.div>
        ))}
      </motion.div>
    </div>
  );
}

export default HowItWorks;

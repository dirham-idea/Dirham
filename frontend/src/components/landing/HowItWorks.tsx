import { UploadSimple, Sparkle, ShieldCheck, CheckCircle, type Icon } from "@phosphor-icons/react";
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
  const lineScale = useTransform(scrollYProgress, [0, 1], [0, 1]);

  return (
    <div
      id="how-it-works"
      ref={sectionRef}
      className="w-full flex flex-col items-center justify-center gap-16 py-20 px-4 scroll-mt-24"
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

      {/* Desktop: horizontal stepper */}
      <motion.div
        initial="hidden"
        whileInView="visible"
        viewport={viewport}
        variants={stagger}
        className="hidden md:flex relative w-full max-w-7xl items-start justify-between"
      >
        {/* connector track + scroll-driven progress line */}
        <div className="absolute left-0 right-0 top-8 h-[3px] bg-gray-200" />
        <motion.div
          style={{ scaleX: lineScale }}
          className="absolute left-0 right-0 top-8 h-[3px] bg-primary origin-left"
        />

        {steps.map((step) => (
          <motion.div
            key={step.stepNumber}
            variants={fadeUp}
            className="flex-1 flex flex-col items-center text-center px-2"
          >
            <div className="relative">
              <div className="size-16 rounded-full bg-primary text-white flex items-center justify-center shadow-lg ring-8 ring-primary/10">
                <step.icon size={26} weight="duotone" />
              </div>
              <div className="absolute -top-1 -right-1 size-6 rounded-full bg-white text-primary text-xs font-bold flex items-center justify-center shadow-md ring-2 ring-primary/20">
                {step.stepNumber}
              </div>
            </div>
            <div className="mt-6 max-w-xs space-y-2">
              <h3 className="text-lg font-extrabold">{step.title}</h3>
              <p className="text-sm text-[#6B7280]">{step.description}</p>
            </div>
          </motion.div>
        ))}
      </motion.div>

      {/* Mobile: vertical timeline */}
      <motion.div
        initial="hidden"
        whileInView="visible"
        viewport={viewport}
        variants={stagger}
        className="md:hidden w-full max-w-2xl"
      >
        <div className="relative">
          <div className="absolute left-4 top-0 bottom-0 w-0.5 bg-gray-200" />
          <div className="space-y-10">
            {steps.map((step) => (
              <motion.div
                key={step.stepNumber}
                variants={fadeUp}
                className="relative pl-14"
              >
                <div className="absolute left-0 top-1.5 size-8 rounded-full bg-primary text-white flex items-center justify-center shadow-md">
                  <step.icon size={16} weight="duotone" />
                </div>
                <div className="space-y-1">
                  <div className="text-xs font-bold text-primary">Step {step.stepNumber}</div>
                  <h3 className="text-lg font-extrabold">{step.title}</h3>
                  <p className="text-sm text-[#6B7280]">{step.description}</p>
                </div>
              </motion.div>
            ))}
          </div>
        </div>
      </motion.div>
    </div>
  );
}

export default HowItWorks;

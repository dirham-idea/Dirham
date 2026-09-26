import { UploadSimple, Sparkle, ShieldCheck, CheckCircle, CaretDown, type Icon } from "@phosphor-icons/react";
import { motion } from "motion/react";
import { fadeUp, viewport } from "./motion-variants";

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
        className="text-center space-y-4 max-w-3xl mb-12"
      >
        <h2 className="text-5xl font-extrabold">How It Works</h2>
        <p className="text-xl text-[#6B7280]">
          From upload to approval in four simple steps — powered by advanced AI technology
        </p>
      </motion.div>

      {/* A vertical node-and-edge workflow: each step is a node, connected
          top-to-bottom by an animated edge, like an automation pipeline. */}
      <div className="w-full max-w-xl">
        {steps.map((step, i) => (
          <div key={step.stepNumber}>
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={viewport}
              transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
              className="relative rounded-2xl border border-gray-200 bg-white p-6 flex items-start gap-4"
            >
              {/* handles: connection points on the node border */}
              {i > 0 && (
                <div className="absolute -top-[7px] left-1/2 -translate-x-1/2 size-3.5 rounded-full bg-white border-2 border-primary z-10" />
              )}
              {i < steps.length - 1 && (
                <div className="absolute -bottom-[7px] left-1/2 -translate-x-1/2 size-3.5 rounded-full bg-white border-2 border-primary z-10" />
              )}

              <div className="size-12 rounded-xl bg-primary text-white flex items-center justify-center shrink-0">
                <step.icon size={24} weight="duotone" />
              </div>
              <div className="flex-1">
                <div className="flex items-center gap-2 mb-1">
                  <span className="text-[11px] font-bold tracking-wide text-primary bg-primary/10 rounded-full px-2 py-0.5">
                    STEP {step.stepNumber}
                  </span>
                </div>
                <h3 className="text-lg font-extrabold">{step.title}</h3>
                <p className="text-sm text-[#6B7280] mt-1">{step.description}</p>
              </div>
            </motion.div>

            {i < steps.length - 1 && (
              <div className="relative flex justify-center h-14">
                <div className="relative w-[3px] h-full rounded-full bg-gray-200 overflow-hidden">
                  {/* ambient flow texture, always animating */}
                  <motion.div
                    className="absolute inset-0"
                    style={{
                      backgroundImage:
                        "repeating-linear-gradient(180deg, rgba(255,149,0,0.6) 0 6px, transparent 6px 14px)",
                      backgroundSize: "100% 14px",
                    }}
                    animate={{ backgroundPositionY: [0, -14] }}
                    transition={{ duration: 0.6, repeat: Infinity, ease: "linear" }}
                  />
                  {/* fills solid once this edge scrolls into view */}
                  <motion.div
                    initial={{ scaleY: 0 }}
                    whileInView={{ scaleY: 1 }}
                    viewport={viewport}
                    transition={{ duration: 0.5, delay: 0.15, ease: "easeOut" }}
                    className="absolute inset-0 bg-primary origin-top"
                  />
                </div>
                <CaretDown
                  size={14}
                  weight="bold"
                  className="absolute -bottom-0.5 text-primary bg-background rounded-full"
                />
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

export default HowItWorks;

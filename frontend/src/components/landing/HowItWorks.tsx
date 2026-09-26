import { UploadSimple, Sparkle, ShieldCheck, CheckCircle, type Icon } from "@phosphor-icons/react";
import { motion } from "motion/react";
import { fadeUp, viewport } from "./motion-variants";

type Step = {
  title: string;
  description: string;
  icon: Icon;
  stepNumber: number;
};

const COMETS = [0, 1, 2];

function HowItWorks() {
  const steps: Step[] = [
    {
      stepNumber: 1,
      title: "Upload Contract",
      description:
        "Upload PDF or DOCX. OCR extracts text instantly.",
      icon: UploadSimple,
    },
    {
      stepNumber: 2,
      title: "AI Analysis",
      description:
        "Extracts key data, flags risks, checks compliance.",
      icon: Sparkle,
    },
    {
      stepNumber: 3,
      title: "Secure Storage",
      description:
        "Hash stored as an immutable, versioned record.",
      icon: ShieldCheck,
    },
    {
      stepNumber: 4,
      title: "Review & Collaborate",
      description:
        "AI chat, clause regeneration, full audit trail.",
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

      <div className="w-full max-w-6xl overflow-x-auto">
        <div className="min-w-[680px] md:min-w-0">
          {/* nodes + connecting circuit line */}
          <div className="relative grid grid-cols-4">
            <div className="absolute left-[12.5%] right-[12.5%] top-1/2 -translate-y-1/2 h-[3px]">
              <div className="relative w-full h-full rounded-full bg-gray-200">
                {/* soft glow */}
                <div className="absolute inset-0 rounded-full bg-primary/40 blur-md" />
                {/* solid charge, animates in once on screen */}
                <motion.div
                  initial={{ scaleX: 0 }}
                  whileInView={{ scaleX: 1 }}
                  viewport={viewport}
                  transition={{ duration: 1, ease: "easeOut" }}
                  className="absolute inset-0 rounded-full bg-primary origin-left"
                />
                {/* traveling sparks, always running */}
                {COMETS.map((i) => (
                  <motion.div
                    key={i}
                    className="absolute top-1/2 left-0 -translate-y-1/2 size-2.5 rounded-full bg-white"
                    style={{ boxShadow: "0 0 10px 3px rgba(255,149,0,0.85)" }}
                    animate={{ left: ["0%", "100%"] }}
                    transition={{
                      duration: 3.6,
                      repeat: Infinity,
                      ease: "linear",
                      delay: i * 1.2,
                    }}
                  />
                ))}
              </div>
            </div>

            {steps.map((step, i) => (
              <div key={step.stepNumber} className="relative flex justify-center">
                <motion.div
                  initial={{ scale: 0.5, opacity: 0 }}
                  whileInView={{ scale: 1, opacity: 1 }}
                  viewport={viewport}
                  transition={{ duration: 0.4, delay: i * 0.1, ease: "backOut" }}
                  className="relative"
                >
                  <div className="absolute inset-0 rounded-full bg-primary/40 blur-lg scale-125" />
                  <div className="relative size-16 md:size-20 rounded-full bg-gradient-to-br from-[#ffb648] to-primary text-white flex items-center justify-center shadow-lg ring-[6px] ring-background">
                    <step.icon size={28} weight="duotone" />
                  </div>
                </motion.div>
              </div>
            ))}
          </div>

          {/* labels */}
          <div className="grid grid-cols-4 gap-4 mt-6">
            {steps.map((step) => (
              <motion.div
                key={step.stepNumber}
                initial={{ opacity: 0, y: 12 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={viewport}
                transition={{ duration: 0.4, ease: "easeOut" }}
                className="text-center px-2"
              >
                <span className="text-[11px] font-bold tracking-wide text-primary">
                  STEP {step.stepNumber}
                </span>
                <h3 className="text-base md:text-lg font-extrabold mt-1">{step.title}</h3>
                <p className="text-xs md:text-sm text-[#6B7280] mt-1">{step.description}</p>
              </motion.div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

export default HowItWorks;

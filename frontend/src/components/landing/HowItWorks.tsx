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

const NODE_POSITIONS = ["12.5%", "37.5%", "62.5%", "87.5%"];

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
      className="w-full flex flex-col items-center justify-center gap-4 py-20 px-4 scroll-mt-24"
    >
      <motion.div
        initial="hidden"
        whileInView="visible"
        viewport={viewport}
        variants={fadeUp}
        className="text-center space-y-4 max-w-3xl mb-8"
      >
        <h2 className="text-5xl font-extrabold">How It Works</h2>
        <p className="text-xl text-[#6B7280]">
          From upload to approval in four simple steps — powered by advanced AI technology
        </p>
      </motion.div>

      {/* Desktop: horizontal pipeline rail feeding into each stage */}
      <div className="hidden md:block w-full max-w-7xl">
        <div className="relative h-8">
          <div className="absolute left-[12.5%] right-[12.5%] top-1/2 -translate-y-1/2 h-1.5 rounded-full bg-gray-200 overflow-hidden">
            <motion.div
              className="absolute inset-0"
              style={{
                backgroundImage:
                  "repeating-linear-gradient(90deg, rgba(255,149,0,0.55) 0 8px, transparent 8px 18px)",
                backgroundSize: "18px 100%",
              }}
              animate={{ backgroundPositionX: [0, -18] }}
              transition={{ duration: 0.7, repeat: Infinity, ease: "linear" }}
            />
            <motion.div
              style={{ scaleX: progressScale }}
              className="absolute inset-0 bg-primary origin-left"
            />
          </div>

          <motion.div
            className="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 size-3.5 rounded-full bg-white ring-4 ring-primary shadow-[0_2px_6px_rgba(0,0,0,0.25)] z-10"
            animate={{
              left: [
                NODE_POSITIONS[0],
                NODE_POSITIONS[0],
                NODE_POSITIONS[1],
                NODE_POSITIONS[1],
                NODE_POSITIONS[2],
                NODE_POSITIONS[2],
                NODE_POSITIONS[3],
                NODE_POSITIONS[3],
              ],
              opacity: [0, 1, 1, 1, 1, 1, 1, 0],
            }}
            transition={{
              duration: 9,
              repeat: Infinity,
              ease: "easeInOut",
              times: [0, 0.06, 0.25, 0.32, 0.52, 0.59, 0.79, 0.86],
            }}
          />

          {NODE_POSITIONS.map((pos, i) => (
            <motion.div
              key={pos}
              style={{ left: pos }}
              className="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 size-4 rounded-full bg-primary ring-4 ring-[#eef1f7]"
              animate={{
                boxShadow: [
                  "0 0 0 0 rgba(255,149,0,0.45)",
                  "0 0 0 10px rgba(255,149,0,0)",
                  "0 0 0 0 rgba(255,149,0,0)",
                ],
              }}
              transition={{
                duration: 2.25,
                repeat: Infinity,
                delay: i * 0.5,
                ease: "easeInOut",
              }}
            />
          ))}
        </div>

        <div className="grid grid-cols-4">
          {steps.map((step) => (
            <div key={step.stepNumber} className="flex justify-center">
              <div className="w-px h-6 bg-gray-200" />
            </div>
          ))}
        </div>

        <motion.div
          initial="hidden"
          whileInView="visible"
          viewport={viewport}
          variants={stagger}
          className="grid grid-cols-4 gap-6"
        >
          {steps.map((step) => (
            <motion.div
              key={step.stepNumber}
              variants={fadeUp}
              className="flex flex-col gap-4 rounded-2xl border border-gray-200 bg-white p-6"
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
            </motion.div>
          ))}
        </motion.div>
      </div>

      {/* Mobile: vertical pipeline rail */}
      <motion.div
        initial="hidden"
        whileInView="visible"
        viewport={viewport}
        variants={stagger}
        className="md:hidden w-full max-w-md relative"
      >
        <div className="absolute left-[22px] top-2 bottom-2 w-1.5 rounded-full bg-gray-200 overflow-hidden">
          <motion.div
            className="absolute inset-0"
            style={{
              backgroundImage:
                "repeating-linear-gradient(180deg, rgba(255,149,0,0.55) 0 8px, transparent 8px 18px)",
              backgroundSize: "100% 18px",
            }}
            animate={{ backgroundPositionY: [0, -18] }}
            transition={{ duration: 0.7, repeat: Infinity, ease: "linear" }}
          />
          <motion.div
            style={{ scaleY: progressScale }}
            className="absolute inset-0 bg-primary origin-top"
          />
        </div>

        <motion.div
          className="absolute left-[22px] -translate-x-1/2 size-3.5 rounded-full bg-white ring-4 ring-primary shadow-[0_2px_6px_rgba(0,0,0,0.25)] z-10"
          animate={{
            top: ["4%", "4%", "36%", "36%", "68%", "68%", "96%", "96%"],
            opacity: [0, 1, 1, 1, 1, 1, 1, 0],
          }}
          transition={{
            duration: 9,
            repeat: Infinity,
            ease: "easeInOut",
            times: [0, 0.06, 0.25, 0.32, 0.52, 0.59, 0.79, 0.86],
          }}
        />

        <div className="space-y-8">
          {steps.map((step, i) => (
            <motion.div key={step.stepNumber} variants={fadeUp} className="relative pl-14">
              <motion.div
                className="absolute left-0 top-0 size-11 rounded-full bg-primary text-white flex items-center justify-center shadow-md"
                animate={{
                  boxShadow: [
                    "0 0 0 0 rgba(255,149,0,0.45)",
                    "0 0 0 10px rgba(255,149,0,0)",
                    "0 0 0 0 rgba(255,149,0,0)",
                  ],
                }}
                transition={{
                  duration: 2.25,
                  repeat: Infinity,
                  delay: i * 0.5,
                  ease: "easeInOut",
                }}
              >
                <step.icon size={20} weight="duotone" />
              </motion.div>
              <div className="space-y-1 pt-1">
                <div className="text-xs font-bold text-primary">Step {step.stepNumber}</div>
                <h3 className="text-lg font-extrabold">{step.title}</h3>
                <p className="text-sm text-[#6B7280]">{step.description}</p>
              </div>
            </motion.div>
          ))}
        </div>
      </motion.div>
    </div>
  );
}

export default HowItWorks;

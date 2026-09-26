import { Brain, LockKey, MagnifyingGlass, GlobeHemisphereWest, type Icon } from "@phosphor-icons/react";
import { motion } from "motion/react";
import { fadeUp, stagger, viewport } from "./motion-variants";

type Feature = {
  title: string;
  description: string;
  icon: Icon;
};

function Features() {
  const features: Feature[] = [
    {
      title: "AI Data Extraction",
      description:
        "Automatically extract parties, key dates, obligations, financials, and jurisdiction from any contract in seconds.",
      icon: Brain,
    },
    {
      title: "Secure Storage",
      description:
        "Contract hashes and version histories are stored as immutable records, giving you proof of authenticity on demand.",
      icon: LockKey,
    },
    {
      title: "Risk Analysis",
      description:
        "Explainable AI flags risky clauses and renders a visual risk map so compliance gaps are impossible to miss.",
      icon: MagnifyingGlass,
    },
    {
      title: "Multilingual Support",
      description:
        "Work in English and Arabic with AI-powered Q&A, summaries, and clause regeneration in both languages.",
      icon: GlobeHemisphereWest,
    },
  ];

  return (
    <div className="w-full flex flex-col items-center justify-center gap-16 relative pb-20 px-4">
      <img src="hero-right-icon.svg" className="absolute right-0 top-0" />
      <img src="hero-left-icon.svg" className="absolute left-0 top-0" />

      <div className="relative border border-solid border-gray-300 size-[360px] rounded-full flex items-center justify-center [perspective:1200px]">
        <motion.div
          animate={{ rotateY: 360 }}
          transition={{ duration: 10, repeat: Infinity, ease: "linear" }}
          style={{ transformStyle: "preserve-3d" }}
          className="bg-[#A9A9A9]/15 size-[250px] rounded-full flex items-center justify-center shadow-[120px_120px_100px_0_rgba(0,0,0,0.2)] border border-solid border-gray-300"
        >
          <img src="logo-square.svg" className="size-[190px]" />
        </motion.div>
      </div>

      <motion.div
        initial="hidden"
        whileInView="visible"
        viewport={viewport}
        variants={fadeUp}
        className="text-center space-y-4 max-w-2xl"
      >
        <h2 className="text-5xl font-extrabold">
          One platform, the whole lifecycle
        </h2>
        <p className="text-xl text-[#6B7280]">
          Everything you need to extract, secure, and understand a contract —
          minus the busywork.
        </p>
      </motion.div>

      <motion.div
        initial="hidden"
        whileInView="visible"
        viewport={viewport}
        variants={stagger}
        className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-x-8 gap-y-12 w-full max-w-6xl"
      >
        {features.map((feature) => (
          <motion.div
            key={feature.title}
            variants={fadeUp}
            className="group relative bg-white border border-gray-100 rounded-2xl p-8 pt-12 flex flex-col items-center gap-3 text-center shadow-[0_1px_3px_rgba(0,0,0,0.06)] hover:shadow-[0_16px_36px_-12px_rgba(0,0,0,0.18)] hover:-translate-y-1.5 transition-all duration-300"
          >
            <div className="absolute -top-6 size-14 rounded-2xl bg-primary/10 text-primary flex items-center justify-center ring-1 ring-primary/20 group-hover:bg-primary group-hover:text-white transition-colors duration-300">
              <feature.icon size={26} weight="duotone" />
            </div>
            <h3 className="text-xl font-extrabold mt-2">{feature.title}</h3>
            <p className="text-sm text-[#6B7280] leading-relaxed">
              {feature.description}
            </p>
          </motion.div>
        ))}
      </motion.div>
    </div>
  );
}

export default Features;

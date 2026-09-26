import { Brain, LockKey, MagnifyingGlass, GlobeHemisphereWest, type Icon } from "@phosphor-icons/react";
import { motion } from "motion/react";
import Coin3D from "./Coin3D";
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

      <div className="relative border border-solid border-gray-300 size-[360px] rounded-full flex items-center justify-center">
        <Coin3D size={250} />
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
        className="w-full max-w-4xl divide-y divide-gray-200"
      >
        {features.map((feature, i) => (
          <motion.div
            key={feature.title}
            variants={fadeUp}
            className="group flex items-start gap-6 md:gap-10 py-8"
          >
            <span className="text-5xl md:text-6xl font-black text-gray-200 tabular-nums leading-none shrink-0 w-14 md:w-20 group-hover:text-primary/30 transition-colors duration-300">
              {String(i + 1).padStart(2, "0")}
            </span>
            <div className="flex-1 flex flex-col md:flex-row md:items-center gap-3 md:gap-10">
              <div className="size-12 rounded-xl bg-primary/10 text-primary flex items-center justify-center shrink-0 group-hover:bg-primary group-hover:text-white transition-colors duration-300">
                <feature.icon size={22} weight="duotone" />
              </div>
              <div className="flex-1">
                <h3 className="text-xl font-extrabold">{feature.title}</h3>
                <p className="text-sm text-[#6B7280] mt-1 max-w-xl">
                  {feature.description}
                </p>
              </div>
            </div>
          </motion.div>
        ))}
      </motion.div>
    </div>
  );
}

export default Features;

import { BrainIcon, FingerprintIcon, GlobeHemisphereWestIcon, KeyIcon, LockIcon, LockKeyIcon, MagnifyingGlassIcon, ShieldCheckIcon, type Icon } from "@phosphor-icons/react";
import { motion } from "motion/react";
import BackgroundMotifs, { type Motif } from "./BackgroundMotifs";
import Coin3D from "./Coin3D";
import { fadeUp, stagger, viewport } from "./motion-variants";

type Feature = {
  title: string;
  description: string;
  icon: Icon;
};

const MOTIFS: Motif[] = [
  // left side
  { icon: ShieldCheckIcon, size: 60, top: "2%", left: "14%", rotate: -8, opacity: 0.16 },
  { logo: true, size: 24, top: "20%", left: "6%", rotate: 12, opacity: 0.22 },
  { icon: LockIcon, size: 26, top: "12%", left: "26%", rotate: 10, opacity: 0.18 },
  { icon: FingerprintIcon, size: 28, top: "40%", left: "20%", rotate: 6, opacity: 0.18 },
  { icon: ShieldCheckIcon, size: 34, top: "51%", left: "10%", rotate: -10, opacity: 0.16 },
  { logo: true, size: 20, top: "59%", left: "23%", rotate: 15, opacity: 0.2 },

  // right side
  { logo: true, size: 56, top: "5%", right: "3%", rotate: -20, opacity: 0.14 },
  { icon: KeyIcon, size: 30, top: "8%", right: "16%", rotate: 18, opacity: 0.2 },
  { icon: LockIcon, size: 38, top: "30%", right: "6%", rotate: -16, opacity: 0.18 },
  { icon: FingerprintIcon, size: 22, top: "47%", right: "28%", rotate: -6, opacity: 0.2 },
  { icon: KeyIcon, size: 26, top: "46%", right: "18%", rotate: -14, opacity: 0.18 },
  { icon: ShieldCheckIcon, size: 44, top: "56%", right: "8%", rotate: 12, opacity: 0.16 },
];

function Features() {
  const features: Feature[] = [
    {
      title: "AI Data Extraction",
      description:
        "Automatically extract parties, key dates, obligations, financials, and jurisdiction from any contract in seconds.",
      icon: BrainIcon,
    },
    {
      title: "Secure Storage",
      description:
        "Contract hashes and version histories are stored as immutable records, giving you proof of authenticity on demand.",
      icon: LockKeyIcon,
    },
    {
      title: "Risk Analysis",
      description:
        "Explainable AI flags risky clauses and renders a visual risk map so compliance gaps are impossible to miss.",
      icon: MagnifyingGlassIcon,
    },
    {
      title: "Multilingual Support",
      description:
        "Work in English and Arabic with AI-powered Q&A, summaries, and clause regeneration in both languages.",
      icon: GlobeHemisphereWestIcon,
    },
  ];

  return (
    <div className="w-full flex flex-col items-center justify-center gap-16 relative pb-20 px-4">
      <img src="hero-right-icon.svg" className="absolute right-0 top-0" />
      <img src="hero-left-icon.svg" className="absolute left-0 top-0" />
      <BackgroundMotifs items={MOTIFS} />

      <div className="relative border border-solid border-gray-300 size-[480px] rounded-full flex items-center justify-center">
        <Coin3D size={340} />
      </div>

      <motion.div
        initial="hidden"
        whileInView="visible"
        viewport={viewport}
        variants={fadeUp}
        className="relative text-center space-y-4 max-w-2xl"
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
        className="relative w-full max-w-4xl divide-y divide-gray-200"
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

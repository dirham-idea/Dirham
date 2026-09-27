import { FileLockIcon, FingerprintIcon, KeyIcon, LockIcon, ScanIcon, ShieldCheckIcon, SirenIcon, TimerIcon, type Icon as PhosphorIcon } from "@phosphor-icons/react";
import { motion } from "motion/react";
import BackgroundMotifs, { type Motif } from "./BackgroundMotifs";
import { fadeUp, stagger, viewport } from "./motion-variants";

const MOTIFS: Motif[] = [
  { icon: LockIcon, size: 44, top: "6%", left: "5%", rotate: -12, opacity: 0.22 },
  { logo: true, size: 32, top: "4%", right: "9%", rotate: 12, opacity: 0.24 },
  { icon: KeyIcon, size: 56, top: "20%", right: "3%", rotate: -24, opacity: 0.2 },
  { icon: FingerprintIcon, size: 30, top: "34%", left: "16%", rotate: 8, opacity: 0.2 },
  { icon: ShieldCheckIcon, size: 80, bottom: "30%", left: "4%", rotate: 6, opacity: 0.16 },
  { icon: FileLockIcon, size: 42, top: "48%", right: "18%", rotate: 14, opacity: 0.22 },
  { logo: true, size: 96, bottom: "2%", right: "10%", rotate: -15, opacity: 0.14 },
  { icon: LockIcon, size: 26, bottom: "16%", right: "34%", rotate: 18, opacity: 0.2 },
  { icon: KeyIcon, size: 24, bottom: "6%", left: "24%", rotate: -10, opacity: 0.22 },
  { logo: true, size: 22, top: "58%", left: "3%", rotate: 20, opacity: 0.22 },
];

type Pain = {
  title: string;
  description: string;
  icon: PhosphorIcon;
};

function Problem() {
  const pains: Pain[] = [
    {
      title: "Hours lost to manual review",
      description:
        "Legal and ops teams spend days combing through PDFs just to find a single clause.",
      icon: TimerIcon,
    },
    {
      title: "Risky terms hide in plain sight",
      description:
        "Unfavorable clauses and missing protections go unnoticed until they become a problem.",
      icon: ScanIcon,
    },
    {
      title: "Compliance gaps surface too late",
      description:
        "Without a paper trail, policy violations aren't caught until an audit — or a dispute.",
      icon: SirenIcon,
    },
  ];

  return (
    <motion.div
      initial="hidden"
      whileInView="visible"
      viewport={viewport}
      variants={stagger}
      className="relative w-full py-14 px-4 overflow-hidden"
    >
      {/* scattered background texture: brand mark + security motifs, faint */}
      <BackgroundMotifs items={MOTIFS} />

      <div className="relative max-w-5xl mx-auto flex flex-col items-center gap-12">
        <motion.div
          variants={fadeUp}
          className="text-center space-y-4 max-w-2xl"
        >
          <h2 className="text-5xl font-extrabold">
            Contracts shouldn&apos;t slow you down
          </h2>
          <p className="text-xl text-[#6B7280]">
            The old way of managing contracts wasn&apos;t built for how fast
            teams move today.
          </p>
        </motion.div>

        <div className="grid sm:grid-cols-3 gap-10 w-full">
          {pains.map((pain) => (
            <motion.div
              key={pain.title}
              variants={fadeUp}
              className="flex flex-col items-center text-center gap-3 px-4"
            >
              <div className="size-14 rounded-2xl bg-primary/10 text-primary flex items-center justify-center">
                <pain.icon size={26} />
              </div>
              <h3 className="text-lg font-extrabold">{pain.title}</h3>
              <p className="text-sm text-[#6B7280]">{pain.description}</p>
            </motion.div>
          ))}
        </div>
      </div>
    </motion.div>
  );
}

export default Problem;

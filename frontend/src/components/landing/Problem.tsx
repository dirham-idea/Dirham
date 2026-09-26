import { HourglassMedium, WarningDiamond, SealWarning, type Icon } from "@phosphor-icons/react";
import { motion } from "motion/react";
import { fadeUp, stagger, viewport } from "./motion-variants";

type Pain = {
  title: string;
  description: string;
  icon: Icon;
};

function Problem() {
  const pains: Pain[] = [
    {
      title: "Hours lost to manual review",
      description:
        "Legal and ops teams spend days combing through PDFs just to find a single clause.",
      icon: HourglassMedium,
    },
    {
      title: "Risky terms hide in plain sight",
      description:
        "Unfavorable clauses and missing protections go unnoticed until they become a problem.",
      icon: WarningDiamond,
    },
    {
      title: "Compliance gaps surface too late",
      description:
        "Without a paper trail, policy violations aren't caught until an audit — or a dispute.",
      icon: SealWarning,
    },
  ];

  return (
    <motion.div
      initial="hidden"
      whileInView="visible"
      viewport={viewport}
      variants={stagger}
      className="w-full py-20 px-4"
    >
      <div className="max-w-5xl mx-auto flex flex-col items-center gap-12">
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
                <pain.icon size={28} weight="duotone" />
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

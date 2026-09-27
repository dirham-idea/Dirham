import { BankIcon, BuildingsIcon, CheckIcon, PackageIcon, ScalesIcon, type Icon } from "@phosphor-icons/react";
import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";
import { cn } from "@/lib/utils";
import { fadeUp, viewport } from "./motion-variants";

type UseCase = {
  id: string;
  title: string;
  description: string;
  icon: Icon;
  benefits: string[];
};

function UseCases() {
  const useCases: UseCase[] = [
    {
      id: "finance",
      title: "Financial Institutions",
      description:
        "Streamline loan agreements, compliance checks, and regulatory documentation with AI-powered analysis.",
      icon: BankIcon,
      benefits: ["Faster contract reviews", "Automated compliance", "Risk detection"],
    },
    {
      id: "legal",
      title: "Legal Departments",
      description:
        "Manage contracts at scale with intelligent clause analysis, policy enforcement, and version control.",
      icon: ScalesIcon,
      benefits: ["Clause regeneration", "Policy management", "Audit trails"],
    },
    {
      id: "procurement",
      title: "Corporate Procurement",
      description:
        "Analyze vendor contracts, identify obligations, and ensure terms align with corporate policies.",
      icon: PackageIcon,
      benefits: ["Vendor analysis", "Term extraction", "Cost tracking"],
    },
    {
      id: "government",
      title: "Government Entities",
      description:
        "Ensure transparency and security in public contracts with secure verification and bilingual support.",
      icon: BuildingsIcon,
      benefits: ["Immutable records", "Arabic/English", "Transparency"],
    },
  ];

  return (
    <div className="w-full bg-gray-50 py-20 px-4">
      <div className="max-w-7xl mx-auto flex flex-col items-center gap-12">
        <motion.div
          initial="hidden"
          whileInView="visible"
          viewport={viewport}
          variants={fadeUp}
          className="text-center space-y-4 max-w-3xl"
        >
          <h2 className="text-5xl font-extrabold">Built for Every Industry</h2>
          <p className="text-xl text-[#6B7280]">
            From financial institutions to government entities — our platform adapts to your needs
          </p>
        </motion.div>

        <motion.div
          initial="hidden"
          whileInView="visible"
          viewport={viewport}
          variants={fadeUp}
          className="w-full"
        >
          <UseCaseTabs useCases={useCases} />
        </motion.div>
      </div>
    </div>
  );
}

export default UseCases;

// Sub-component: a lightweight tab switcher scoped to this section, with a
// sliding underline indicator and a quick crossfade instead of a jarring
// full-width slide transition.
function UseCaseTabs({ useCases }: { useCases: UseCase[] }) {
  const [activeId, setActiveId] = useState(useCases[0]?.id ?? "");
  const active = useCases.find((u) => u.id === activeId) ?? useCases[0];

  return (
    <div className="w-full">
      <div className="flex flex-wrap justify-center gap-2 border-b border-gray-200 mb-8">
        {useCases.map((u) => (
          <button
            key={u.id}
            onClick={() => setActiveId(u.id)}
            className={cn(
              "relative px-5 py-3 text-sm md:text-base font-semibold transition-colors cursor-pointer",
              activeId === u.id ? "text-primary" : "text-gray-500 hover:text-gray-800"
            )}
          >
            {u.title}
            {activeId === u.id && (
              <motion.div
                layoutId="use-case-underline"
                className="absolute left-0 right-0 -bottom-px h-0.5 bg-primary"
                transition={{ type: "spring", stiffness: 420, damping: 38 }}
              />
            )}
          </button>
        ))}
      </div>

      <div className="bg-white/60 backdrop-blur-sm rounded-3xl border border-gray-200 p-6 md:p-10 overflow-hidden">
        <AnimatePresence mode="wait">
          <motion.div
            key={active.id}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            transition={{ duration: 0.25, ease: "easeOut" }}
          >
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 items-start">
              <div className="lg:col-span-4 flex lg:flex-col gap-4 items-center lg:items-start">
                <div className="size-16 rounded-2xl bg-primary text-white flex items-center justify-center shadow-lg">
                  <active.icon size={28} weight="duotone" />
                </div>
                <div>
                  <h3 className="text-3xl font-extrabold">{active.title}</h3>
                  <p className="text-[#6B7280] mt-2">{active.description}</p>
                </div>
              </div>

              <div className="lg:col-span-8">
                <div className="relative overflow-hidden rounded-2xl p-6 md:p-8 bg-linear-to-r from-primary/5 via-transparent to-transparent">
                  <h4 className="text-lg font-bold mb-4">Why it matters</h4>
                  <ul className="space-y-3">
                    {active.benefits.map((b) => (
                      <li key={b} className="flex items-start gap-3">
                        <span className="mt-1 size-5 rounded-full bg-primary/10 text-primary flex items-center justify-center">
                          <CheckIcon size={14} weight="bold" />
                        </span>
                        <span className="text-gray-700">{b}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>
          </motion.div>
        </AnimatePresence>
      </div>
    </div>
  );
}

import { Link } from "@tanstack/react-router";
import { motion, useReducedMotion } from "motion/react";
import { ArrowRightIcon, BriefcaseIcon, ChatsCircleIcon, FunnelSimpleIcon, PencilSimpleIcon } from "@phosphor-icons/react";
import type { LawDomainOption, Lawyer } from "@/actions/lawyers";
import { LawyerCard } from "@/components/lawyers/lawyer-card";
import { fadeUp, viewport } from "./motion-variants";

/*
 * The lawyer directory (FR-LAW-19) for lawyers. There are no real listings
 * to show yet, and N-7 forbids inventing any: the card below is the app's
 * own LawyerCard filled with a placeholder and labelled as a preview of the
 * visitor's listing, never presented as a lawyer who is on Derham.
 */

const DOMAINS: LawDomainOption[] = [
  { slug: "labor", name: "Labor law", name_fr: "Droit du travail" },
  { slug: "data", name: "Personal data protection", name_fr: "Protection des données personnelles" },
];

const PREVIEW: Lawyer = {
  id: "preview",
  full_name: "Maître [your name]",
  bar: "Barreau de [your bar]",
  bar_number: null,
  wilaya: "Alger",
  domains: ["labor", "data"],
  languages: ["ar", "fr"],
  bio: "What you handle, in your own words.",
  email: null,
  phone: null,
  website: null,
  bar_verified: false,
  updated_at: "",
};

const STEPS = [
  {
    icon: PencilSimpleIcon,
    title: "List yourself",
    text: "Your bar, wilaya, areas of law, languages and how to reach you. Edit, hide or remove it at any time.",
  },
  {
    icon: ChatsCircleIcon,
    title: "Get suggested where it matters",
    text: "When someone asks the assistant a question in one of your areas, your listing appears under the answer, lawyers in their wilaya first.",
  },
  {
    icon: FunnelSimpleIcon,
    title: "Be found in the directory",
    text: "People search by area of law, wilaya and language. Your bar membership reads self-declared until Derham has checked it.",
  },
];

function ForLawyers() {
  const reduce = useReducedMotion() ?? false;
  const rise = (i: number) => ({
    initial: reduce ? false : { opacity: 0, y: 14 },
    whileInView: { opacity: 1, y: 0 },
    viewport: { once: true, amount: 0.5 },
    transition: { duration: 0.55, delay: i * 0.12, ease: [0.22, 1, 0.36, 1] as const },
  });

  return (
    <section id="lawyers" className="relative isolate w-full scroll-mt-24 overflow-clip px-4 py-20 md:py-28">
      <div className="mx-auto grid max-w-6xl items-center gap-12 lg:grid-cols-[1.05fr_0.95fr] lg:gap-16">
        {/* --- the answer, then the listing under it --- */}
        <div className="order-2 lg:order-1">
          <div className="rounded-2xl border border-[#d6dae3] bg-[#eff2f9] p-4 shadow-[0_1px_2px_rgba(16,18,28,.05),0_28px_60px_-28px_rgba(31,41,72,.38)] md:p-5">
            <motion.div {...rise(0)} className="ml-auto w-fit max-w-[88%] rounded-2xl bg-primary px-4 py-2 text-[13.5px] text-primary-foreground">
              Mon employeur à Alger veut mettre fin à mon contrat pendant la période d'essai. Qui peut m'aider ?
            </motion.div>
            <motion.div {...rise(1)} className="mt-3 flex gap-2.5">
              <img src="/logo-square.svg" alt="" className="size-7 shrink-0" />
              <div className="min-w-0 flex-1 space-y-3 rounded-2xl border border-[#eceef2] bg-white px-4 py-3">
                <p className="text-[13px] leading-relaxed text-[#2a2c33]">
                  … L'article 20 de la loi 90-11 permet de rompre pendant la période d'essai. Les avocats listés ci-dessous
                  exercent en <b>droit du travail</b>, à Alger en priorité.
                </p>
                <div className="space-y-2 border-t border-[#eceef2] pt-3">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-[12px] font-medium text-[#1d1f26]">Lawyers listed for this area of law</p>
                    <span className="shrink-0 whitespace-nowrap rounded-full border border-dashed border-[#e0a46a] bg-[#fff8ec] px-2 py-0.5 text-[10.5px] font-medium text-[#ca3500]">
                      Preview of your listing
                    </span>
                  </div>
                  <motion.div {...rise(2)}>
                    <LawyerCard lawyer={PREVIEW} domains={DOMAINS} compact />
                  </motion.div>
                </div>
              </div>
            </motion.div>
          </div>
        </div>

        {/* --- the pitch to lawyers --- */}
        <motion.div initial="hidden" whileInView="visible" viewport={viewport} variants={fadeUp} className="order-1 space-y-7 lg:order-2">
          <div className="space-y-4">
            <p className="flex items-center gap-2 text-[13px] font-semibold tracking-wide text-[#ca3500] uppercase">
              <BriefcaseIcon size={15} />
              For lawyers
            </p>
            <h2 className="text-3xl font-semibold tracking-[-0.02em] text-balance md:text-[44px] md:leading-tight">
              Be there when someone needs a lawyer in your field
            </h2>
            <p className="text-base text-pretty text-[#5b5f6b] md:text-[17px]">
              The law assistant explains what the law says. When a situation needs a lawyer, it points to the lawyers
              listed for that area of law, never a name it made up.
            </p>
          </div>
          <ol className="space-y-4">
            {STEPS.map(({ icon: Icon, title, text }, i) => (
              <li key={title} className="flex gap-3.5">
                <span className="grid size-9 shrink-0 place-items-center rounded-md bg-[#15171c] text-white">
                  <Icon size={17} />
                </span>
                <div>
                  <p className="text-[15px] font-medium text-[#1d1f26]">
                    <span className="mr-1.5 text-[#9a9ca4]">{i + 1}.</span>
                    {title}
                  </p>
                  <p className="mt-0.5 text-[14px] leading-relaxed text-pretty text-[#5b5f6b]">{text}</p>
                </div>
              </li>
            ))}
          </ol>
          <div className="flex flex-wrap items-center gap-3">
            <Link
              to="/register"
              className="inline-flex items-center gap-2 rounded-full bg-primary px-5 py-2.5 text-sm font-semibold text-zinc-950 transition-colors hover:bg-primary/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
            >
              List yourself
              <ArrowRightIcon size={15} weight="bold" />
            </Link>
            <Link
              to="/lawyers"
              className="inline-flex items-center gap-2 rounded-full border border-[#d6dae3] bg-white px-5 py-2.5 text-sm font-semibold text-[#1d1f26] transition-colors hover:bg-[#f3f5f9] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
            >
              Find a lawyer
            </Link>
          </div>
        </motion.div>
      </div>
    </section>
  );
}

export default ForLawyers;

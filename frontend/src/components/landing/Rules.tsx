import { ScalesIcon, UsersThreeIcon } from "@phosphor-icons/react";
import { motion, useReducedMotion } from "motion/react";
import { fadeUp, viewport } from "./motion-variants";

/*
 * The rules Derham works by: the Algerian texts that apply to a
 * contract-review service, and the rules for the people who use it.
 * Every line describes what the product does today (roles in
 * app/deps/roles.py, approvals in app/api/approvals.py, rewrites that wait
 * for a person, failures reported as failures per PRD NFR-01). Never turn
 * this into a compliance claim the product cannot back.
 */

type Law = {
  ref: string;
  date: string;
  title: string;
  covers: string;
  derham: string;
};

const LAWS: Law[] = [
  {
    ref: "Law 18-07",
    date: "10 June 2018, amended by Law 25-11 of 24 July 2025",
    title: "Personal data",
    covers:
      "Personal data must be processed for a stated purpose, kept secure, and open to the person's rights of access and correction.",
    derham:
      "Contracts are processed only to review them. Access is limited by role inside your organization, and every action is logged.",
  },
  {
    ref: "Law 15-04",
    date: "1 February 2015",
    title: "Electronic signatures",
    covers: "Sets when an electronic signature has legal effect and who may certify it.",
    derham:
      "Marking a contract as signed in Derham records your decision. It is not an electronic signature under this law.",
  },
  {
    ref: "Journal Officiel",
    date: "The official gazette",
    title: "Source of every article",
    covers: "Algerian laws take effect through their publication in the Journal Officiel.",
    derham:
      "Article text is copied from it, never written by AI, and a finding's quote is checked word for word against it.",
  },
];

const TERMS: { title: string; text: string }[] = [
  {
    title: "Upload what you may share",
    text: "Upload only contracts you are entitled to share. You remain responsible for the personal data they contain.",
  },
  {
    title: "Derham assists, it does not advise",
    text: "Findings support your review and are not legal advice. Each one cites its article so a lawyer can check it.",
  },
  {
    title: "A person decides",
    text: "Derham never approves or signs a contract. Rewritten clauses and approvals wait for someone on your team.",
  },
  {
    title: "Access follows roles",
    text: "Admins manage members, editors change contracts, viewers read them. Accounts are personal and not to be shared.",
  },
  {
    title: "A failed check is reported",
    text: "When a model or the law database is unavailable, the check is marked failed, never passed.",
  },
];

const EASE = [0.22, 1, 0.36, 1] as const;

function Rules() {
  const reduce = useReducedMotion() ?? false;
  const row = (i: number) => ({
    initial: reduce ? false : { opacity: 0, y: 12 },
    whileInView: { opacity: 1, y: 0 },
    viewport: { once: true, amount: 0.4 },
    transition: { duration: 0.55, delay: i * 0.07, ease: EASE },
  });

  return (
    <section id="rules" className="relative isolate w-full scroll-mt-24 overflow-clip px-4 py-20 md:py-28">
      <motion.div initial="hidden" whileInView="visible" viewport={viewport} variants={fadeUp} className="mx-auto mb-12 max-w-3xl space-y-4 text-center md:mb-14">
        <h2 className="text-3xl font-semibold tracking-[-0.02em] text-balance md:text-[44px] md:leading-tight">The rules Derham works by</h2>
        <p className="text-base text-pretty text-[#5b5f6b] md:text-[17px]">
          The Algerian texts that apply to the service, and the rules for everyone who uses it
        </p>
      </motion.div>

      <div className="mx-auto grid max-w-6xl gap-6 lg:grid-cols-[1.15fr_1fr] lg:items-start">
        {/* --- the law --- */}
        <div className="rounded-2xl border border-[#d6dae3] bg-white shadow-[0_1px_2px_rgba(16,18,28,.05),0_28px_60px_-28px_rgba(31,41,72,.38)]">
          <header className="flex items-center gap-3 border-b border-[#eceef2] px-6 py-5 md:px-8">
            <span className="grid size-9 place-items-center rounded-md bg-[#15171c] text-white">
              <ScalesIcon size={18} />
            </span>
            <div>
              <h3 className="text-[16px] font-semibold text-[#1d1f26]">The law we follow</h3>
              <p className="text-[13px] text-[#7a7d86]">What each text asks, and what Derham does about it</p>
            </div>
          </header>
          <ol>
            {LAWS.map((law, i) => (
              <motion.li
                key={law.ref}
                {...row(i)}
                className="grid gap-4 border-b border-[#eceef2] px-6 py-6 last:border-b-0 md:grid-cols-[150px_1fr] md:gap-6 md:px-8"
              >
                <div>
                  <p className="font-serif text-[19px] font-semibold text-[#1d1f26]">{law.ref}</p>
                  <p className="mt-1 text-[12.5px] leading-snug text-[#7a7d86]">{law.date}</p>
                </div>
                <div className="min-w-0">
                  <p className="text-[14.5px] font-medium text-[#1d1f26]">{law.title}</p>
                  <p className="mt-1 text-[14px] leading-relaxed text-pretty text-[#5b5f6b]">{law.covers}</p>
                  <div className="mt-3 rounded-lg border border-[#f3dcb8] bg-[#fff8ec] px-3.5 py-2.5">
                    <p className="text-[12.5px] font-medium text-[#ca3500]">In Derham</p>
                    <p className="mt-0.5 text-[13.5px] leading-relaxed text-pretty text-[#45474f]">{law.derham}</p>
                  </div>
                </div>
              </motion.li>
            ))}
          </ol>
        </div>

        {/* --- the rules for users --- */}
        <div className="rounded-2xl border border-[#d6dae3] bg-[#f7f9fc]">
          <header className="flex items-center gap-3 border-b border-[#e3e6ee] px-6 py-5 md:px-8">
            <span className="grid size-9 place-items-center rounded-md border border-[#d6dae3] bg-white text-[#45474f]">
              <UsersThreeIcon size={18} />
            </span>
            <div>
              <h3 className="text-[16px] font-semibold text-[#1d1f26]">Rules for users</h3>
              <p className="text-[13px] text-[#7a7d86]">What we ask of every team on Derham</p>
            </div>
          </header>
          <ol className="px-6 py-3 md:px-8">
            {TERMS.map((t, i) => (
              <motion.li key={t.title} {...row(i + 1)} className="flex gap-4 border-b border-[#e3e6ee] py-5 last:border-b-0">
                <span className="w-12 shrink-0 font-serif text-[15px] font-semibold whitespace-nowrap text-[#ca3500] tabular-nums">Art. {i + 1}</span>
                <div className="min-w-0">
                  <p className="text-[14.5px] font-medium text-[#1d1f26]">{t.title}</p>
                  <p className="mt-1 text-[14px] leading-relaxed text-pretty text-[#5b5f6b]">{t.text}</p>
                </div>
              </motion.li>
            ))}
          </ol>
        </div>
      </div>

      <p className="mx-auto mt-8 max-w-3xl text-center text-[12.5px] text-pretty text-[#7a7d86]">
        A summary of how Derham applies these texts, not legal advice. The full text of each law is published in the Journal Officiel
      </p>
    </section>
  );
}

export default Rules;

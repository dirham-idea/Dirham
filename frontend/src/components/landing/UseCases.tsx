import { ArrowsClockwiseIcon, CheckIcon, FileTextIcon, WarningIcon } from "@phosphor-icons/react";
import { motion, useReducedMotion } from "motion/react";
import { useRef, type ReactNode } from "react";
import { fadeUp, viewport } from "./motion-variants";

const EASE = [0.22, 1, 0.36, 1] as const;
const photo = (id: string) => `https://images.unsplash.com/${id}?w=1200&q=80&auto=format&fit=crop`;

type Team = {
  id: string;
  title: string;
  documents: string;
  description: string;
  photo: string;
  alt: string;
  capabilities: string[];
  file: string;
  sheet: ReactNode;
};

/* ---------- example documents, one per team ---------- */

function Finding({ risk, children }: { risk: boolean; children: ReactNode }) {
  return (
    <p className={`mt-2.5 flex items-center gap-1.5 text-[12px] font-medium ${risk ? "text-[#b2432c]" : "text-[#2f8a5f]"}`}>
      {risk ? <WarningIcon size={13} weight="bold" /> : <CheckIcon size={13} weight="bold" />}
      {children}
    </p>
  );
}

const TEAMS: Team[] = [
  {
    id: "finance",
    title: "Financial institutions",
    documents: "Loan and credit agreements",
    description: "Check loan agreements and regulatory documents against your credit and compliance policies, clause by clause",
    photo: photo("photo-1454165804606-c3d57bc86b40"),
    alt: "An analyst taking notes beside two laptops",
    capabilities: ["Extracts rates, fees and guarantees", "Flags terms outside your credit policy", "Cites the Algerian article behind each finding"],
    file: "Loan_agreement_v4.pdf",
    sheet: (
      <>
        <p className="font-serif text-[12.5px] leading-relaxed text-[#2a2c33]">
          <b>11.2 Early repayment.</b> A fee of <mark className="rounded-[2px] bg-[#fbd3c8] px-0.5 text-inherit">4% of the outstanding amount</mark> applies.
        </p>
        <Finding risk>Above your policy limit of 2%</Finding>
      </>
    ),
  },
  {
    id: "legal",
    title: "Legal departments",
    documents: "NDAs and commercial contracts",
    description: "Review every contract against your own policies, rewrite weak clauses and keep each version",
    photo: photo("photo-1521791055366-0d553872125f"),
    alt: "A contract being signed with a pen",
    capabilities: ["Rewrites weak clauses for your approval", "Keeps every version of the contract", "Manages your policies in one place"],
    file: "NDA_Numidia_v2.docx",
    sheet: (
      <>
        <p className="font-serif text-[12.5px] leading-relaxed text-[#7a7d86] line-through decoration-[#c2553f]/60">
          Confidentiality lasts as long as either party wishes.
        </p>
        <p className="mt-1 font-serif text-[12.5px] leading-relaxed text-[#2a2c33]">
          <mark className="rounded-[2px] bg-[#ffe6b8] px-0.5 text-inherit">Confidentiality lasts five years after the agreement ends.</mark>
        </p>
        <p className="mt-2.5 flex items-center gap-1.5 text-[12px] font-medium text-[#ca3500]">
          <ArrowsClockwiseIcon size={13} weight="bold" />
          Clause rewritten, waiting for your approval
        </p>
      </>
    ),
  },
  {
    id: "procurement",
    title: "Corporate procurement",
    documents: "Supplier and purchase contracts",
    description: "Pull obligations out of supplier contracts and flag terms that break your purchasing policies",
    photo: photo("photo-1553413077-190dd305871c"),
    alt: "Shelves of stock in a warehouse aisle",
    capabilities: ["Pulls out obligations, dates and amounts", "Flags terms that break purchasing policy", "Answers questions about any contract"],
    file: "Supplier_contract_Atlas.pdf",
    sheet: (
      <table className="w-full text-left text-[12px]">
        <thead>
          <tr className="text-[11px] text-[#7a7d86]">
            <th className="pb-1.5 font-normal">Party</th>
            <th className="pb-1.5 font-normal">Obligation</th>
            <th className="pb-1.5 text-right font-normal">Due</th>
          </tr>
        </thead>
        <tbody className="text-[#2a2c33]">
          {[
            ["Supplier", "Deliver each order", "10 days"],
            ["Client", "Pay each invoice", "60 days"],
            ["Supplier", "Stock report", "Monthly"],
          ].map((r) => (
            <tr key={r[1]} className="border-t border-[#eceef2]">
              <td className="py-1.5 text-[#5b5f6b]">{r[0]}</td>
              <td className="py-1.5">{r[1]}</td>
              <td className="py-1.5 text-right tabular-nums">{r[2]}</td>
            </tr>
          ))}
        </tbody>
      </table>
    ),
  },
  {
    id: "government",
    title: "Government entities",
    documents: "Public contracts and tenders",
    description: "Check public contracts against Algerian law and read them in Arabic and English",
    photo: photo("photo-1436450412740-6b988f486c6b"),
    alt: "Stone columns of a public building",
    capabilities: ["Reads Arabic and English contracts", "Checks clauses against the Journal Officiel", "Keeps a versioned record of each review"],
    file: "Public_contract_2026.pdf",
    sheet: (
      <>
        <p dir="rtl" lang="ar" className="text-[13px] leading-relaxed text-[#2a2c33]">
          يخضع هذا العقد للقانون الجزائري وتختص محاكم الجزائر العاصمة بالنزاعات.
        </p>
        <p className="mt-1 font-serif text-[12px] leading-relaxed text-[#5b5f6b]">
          This contract is governed by Algerian law and disputes go to the courts of Algiers.
        </p>
        <Finding risk={false}>Compliant, 1 article cited and checked</Finding>
      </>
    ),
  },
];

/* ---------- card ---------- */

function TeamCard({ team, index }: { team: Team; index: number }) {
  return (
    <motion.article
      initial={{ opacity: 0, y: 28 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, amount: 0.25 }}
      transition={{ duration: 0.7, delay: (index % 2) * 0.12, ease: EASE }}
      tabIndex={0}
      className={`group overflow-hidden rounded-xl border border-[#d6dae3] bg-white shadow-[0_1px_2px_rgba(16,18,28,.05),0_24px_48px_-28px_rgba(31,41,72,.32)] outline-none transition-[box-shadow,border-color] duration-300 hover:border-[#c9cdd6] hover:shadow-[0_1px_2px_rgba(16,18,28,.05),0_32px_60px_-28px_rgba(31,41,72,.42)] focus-visible:ring-2 focus-visible:ring-[#ff9500] focus-visible:ring-offset-2 focus-visible:ring-offset-[#eff2f9] ${
        index % 2 ? "md:mt-14" : ""
      }`}
    >
      {/* photo, graded so the four read as one set, with the team's
          example document sliding up over it on hover or focus */}
      <div className="relative aspect-[4/3] overflow-hidden md:aspect-[16/10] bg-[#2a2c33]">
        <img
          src={team.photo}
          alt={team.alt}
          loading="lazy"
          className="absolute inset-0 size-full object-cover [filter:saturate(.62)_contrast(1.06)_brightness(.96)_sepia(.12)] transition-transform duration-[1200ms] ease-[cubic-bezier(.22,1,.36,1)] group-hover:scale-[1.04] group-focus-visible:scale-[1.04]"
        />
        <div className="absolute inset-0 bg-[linear-gradient(180deg,rgba(21,23,28,0)_40%,rgba(21,23,28,.55))]" />
        <span className="absolute top-4 left-4 rounded-md bg-white/92 px-2.5 py-1 text-[12px] font-medium text-[#1d1f26] backdrop-blur-sm">
          {team.documents}
        </span>

        <div className="absolute inset-x-4 bottom-4 transition-[transform,opacity] duration-500 ease-[cubic-bezier(.22,1,.36,1)] pointer-fine:translate-y-[calc(100%+20px)] pointer-fine:opacity-0 pointer-fine:group-hover:translate-y-0 pointer-fine:group-hover:opacity-100 pointer-fine:group-focus-visible:translate-y-0 pointer-fine:group-focus-visible:opacity-100">
          <div className="rounded-lg border border-white/60 bg-white/96 p-3.5 shadow-[0_18px_40px_-18px_rgba(0,0,0,.5)] backdrop-blur-sm">
            <p className="mb-2 flex items-center gap-1.5 text-[11.5px] text-[#7a7d86]">
              <FileTextIcon size={13} />
              {team.file}
            </p>
            {team.sheet}
          </div>
        </div>
      </div>

      <div className="p-6 md:p-7">
        <h3 className="text-xl font-semibold tracking-[-0.01em] text-[#0d0f14]">{team.title}</h3>
        <p className="mt-2 text-[15px] leading-relaxed text-pretty text-[#5b5f6b]">{team.description}</p>
        <ul className="mt-5 space-y-2.5 border-t border-[#eceef2] pt-5">
          {team.capabilities.map((c) => (
            <li key={c} className="flex items-start gap-2.5 text-[14px] text-[#45474f]">
              <CheckIcon size={15} weight="bold" className="mt-0.5 shrink-0 text-[#ff9500]" />
              {c}
            </li>
          ))}
        </ul>
      </div>
    </motion.article>
  );
}

/* ---------- section ---------- */

function UseCases() {
  const section = useRef<HTMLElement>(null);
  const reduce = useReducedMotion();

  // the background's orange dots follow the pointer; with no pointer over
  // the section they drift on their own (CSS), so the effect never stalls
  const onMove = (e: React.PointerEvent<HTMLElement>) => {
    if (reduce || e.pointerType !== "mouse") return;
    const el = section.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    el.style.setProperty("--spot-x", `${e.clientX - r.left - 360}px`);
    el.style.setProperty("--spot-y", `${e.clientY - r.top - 360}px`);
    el.dataset.pointer = "on";
  };
  const onLeave = () => {
    if (section.current) delete section.current.dataset.pointer;
  };

  return (
    <section
      ref={section}
      onPointerMove={onMove}
      onPointerLeave={onLeave}
      className="uc-section relative isolate w-full overflow-clip px-4 py-20 md:py-28"
    >
      <div aria-hidden className="pointer-events-none absolute inset-0 -z-10">
        {/* a quiet ruled field: fine grey dots, a lighter paper band through
            the middle, and orange dots revealed under a moving spotlight */}
        <div className="absolute inset-0 bg-[radial-gradient(70%_55%_at_50%_45%,rgba(255,255,255,.75),transparent_75%)]" />
        <div className="absolute inset-0 bg-[radial-gradient(circle,rgba(16,18,28,.09)_1px,transparent_1.3px)] bg-size-[22px_22px] mask-[linear-gradient(transparent,#000_18%,#000_82%,transparent)]" />
        <div className="uc-spot absolute inset-0">
          <div className="absolute inset-0 bg-[radial-gradient(circle,#ff9500_1.6px,transparent_2px)] bg-size-[22px_22px]" />
          <div className="absolute inset-0 bg-[rgba(255,170,50,.10)]" />
        </div>
        <div className="absolute top-[12%] left-1/2 h-[520px] w-[900px] -translate-x-1/2 rounded-full bg-[radial-gradient(closest-side,rgba(255,180,60,.14),transparent)]" />
      </div>

      <div className="mx-auto flex max-w-6xl flex-col items-center gap-12 md:gap-16">
        <motion.div
          initial="hidden"
          whileInView="visible"
          viewport={viewport}
          variants={fadeUp}
          className="max-w-3xl space-y-4 text-center"
        >
          <h2 className="text-3xl font-semibold tracking-[-0.02em] text-balance md:text-[44px] md:leading-tight">Built for teams that sign contracts</h2>
          <p className="text-base text-pretty text-[#5b5f6b] md:text-[17px]">
            Finance, legal, procurement and public-sector teams each get checks against their own policies
          </p>
        </motion.div>

        <div className="grid w-full gap-6 md:grid-cols-2 md:gap-8">
          {TEAMS.map((t, i) => (
            <TeamCard key={t.id} team={t} index={i} />
          ))}
        </div>
        <p className="-mt-4 text-xs text-[#7a7d86] md:-mt-8">
          Example documents, for illustration. Photos from Unsplash
        </p>
      </div>
    </section>
  );
}

export default UseCases;

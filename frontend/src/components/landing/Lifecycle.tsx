import { CheckCircleIcon, FileTextIcon, WarningCircleIcon } from "@phosphor-icons/react";
import { AnimatePresence, motion, useMotionValueEvent, useReducedMotion, useScroll, useSpring, useTransform } from "motion/react";
import { useRef, useState, type ReactNode } from "react";

const STEPS = [
  {
    title: "Data extraction",
    description: "Pulls parties, key dates, obligations, financials and jurisdiction from any contract in seconds.",
  },
  {
    title: "Secure storage",
    description: "Every version is saved with its author and a content hash, and changes go into a tamper-evident activity log.",
  },
  {
    title: "Risk analysis",
    description: "Flags risky clauses with an explanation and maps them, so compliance gaps are hard to miss.",
  },
  {
    title: "English and Arabic",
    description: "Questions, summaries and clause regeneration work in both languages.",
  },
];
const N = STEPS.length;
const EASE = [0.22, 1, 0.36, 1] as const;

/* ---------- the viewer: one sample contract, annotated per step ---------- */

// sidebar heading, its count, and the footnote, per step
const PANEL = [
  { title: "Extracted fields", meta: "6 of 6", note: "All required fields found" },
  { title: "Version history", meta: "3 versions", note: "Every version is hashed on upload" },
  { title: "Findings", meta: "1 high risk", note: "Checked against your procurement policy" },
  { title: "Arabic version", meta: "2 clauses", note: "The same clauses, in Arabic" },
];

type Tone = "extract" | "risk" | "lang";
// highlighter fills; the 1.5px shadow in the same colour gives the text air
// without changing the layout
const HL: Record<Tone, string> = {
  extract: "bg-[#ffe6b8] shadow-[0_0_0_1.5px_#ffe6b8]",
  risk: "bg-[#fbd3c8] shadow-[0_0_0_1.5px_#fbd3c8]",
  lang: "bg-[#dde4f1] shadow-[0_0_0_1.5px_#dde4f1]",
};
const BAR: Record<Tone, string> = { extract: "bg-[#f0a020]", risk: "bg-[#c2553f]", lang: "bg-[#7d8db0]" };

function Hl({ on, tone, children }: { on: boolean; tone: Tone; children: ReactNode }) {
  return (
    <span className={`box-decoration-clone transition-[background-color,box-shadow] duration-500 ${on ? HL[tone] : "shadow-[0_0_0_1.5px_transparent]"}`}>
      {children}
    </span>
  );
}

// a clause, with a change bar in the left margin when it is annotated
function Clause({ n, title, bar, children }: { n: string; title: string; bar?: Tone | false; children: ReactNode }) {
  return (
    <div className="relative mt-2.5">
      <span
        aria-hidden
        className={`absolute top-[3px] bottom-[3px] -left-4 w-[2px] transition-opacity duration-500 ${bar ? `${BAR[bar]} opacity-100` : "opacity-0"}`}
      />
      <span className="font-semibold text-[#15171c]">
        {n} {title}.
      </span>{" "}
      {children}
    </div>
  );
}

function Page({ step }: { step: number }) {
  const ex = step === 0;
  return (
    <div className="relative rounded-[2px] bg-white px-8 pt-7 pb-9 font-serif text-[12.5px] leading-[1.7] text-[#2a2c33] shadow-[0_1px_3px_rgba(16,18,28,.10),0_0_0_1px_rgba(16,18,28,.05)]">
      <div className="text-center">
        <p className="text-[15px] font-semibold text-[#15171c]">Supply Agreement</p>
        <p className="mt-0.5 font-sans text-[10.5px] text-[#7a7d86]">Atlas Logistique SARL and Numidia Retail SPA</p>
      </div>
      <div className="mt-4 mb-1 h-px bg-[#e4e6eb]" />

      <Clause n="1." title="Parties" bar={ex && "extract"}>
        This agreement is made between <Hl on={ex} tone="extract">Atlas Logistique SARL</Hl>, Algiers (the Supplier), and{" "}
        <Hl on={ex} tone="extract">Numidia Retail SPA</Hl>, Oran (the Client).
      </Clause>
      <Clause n="2." title="Term" bar={ex && "extract"}>
        It takes effect on <Hl on={ex} tone="extract">1 March 2026</Hl> and runs for <Hl on={ex} tone="extract">24 months</Hl>.
      </Clause>
      <Clause n="3." title="Payment" bar={ex && "extract"}>
        Invoices are payable within <Hl on={ex} tone="extract">60 days</Hl> of receipt.
      </Clause>
      <Clause n="4.2" title="Liability" bar={step === 2 ? "risk" : step === 3 && "lang"}>
        <Hl on={step === 3} tone="lang">
          The Supplier shall not be liable for any loss arising from{" "}
          <Hl on={step === 2} tone="risk">delays of any duration, whatever their cause</Hl>.
        </Hl>
      </Clause>
      <Clause n="9.1" title="Governing law" bar={ex ? "extract" : step === 3 && "lang"}>
        <Hl on={step === 3} tone="lang">
          This contract is governed by <Hl on={ex} tone="extract">Algerian law</Hl> and disputes go to the courts of Algiers.
        </Hl>
      </Clause>

      {/* the signature line the stored record carries */}
      <div className={`mt-5 flex items-end justify-between gap-4 border-t border-[#e4e6eb] pt-3 font-sans transition-opacity duration-500 ${step === 1 ? "opacity-100" : "opacity-0"}`}>
        <div>
          <p className="text-[10.5px] text-[#7a7d86]">Signed electronically</p>
          <p className="text-[11.5px] font-medium text-[#1d1f26]">14 March 2026, 10:42</p>
        </div>
        <p className="font-mono text-[10px] text-[#7a7d86]">sha256 a41f…9c2e</p>
      </div>

      <p className="absolute inset-x-0 bottom-3 text-center font-sans text-[10px] text-[#9a9da6]">2</p>
    </div>
  );
}

function Field({ k, v }: { k: string; v: string }) {
  return (
    <div className="border-b border-[#eceef2] py-2 last:border-0">
      <p className="text-[11px] text-[#7a7d86]">{k}</p>
      <p className="mt-0.5 text-[12.5px] font-medium text-[#1d1f26]">{v}</p>
    </div>
  );
}

function Side({ step }: { step: number }) {
  if (step === 0)
    return (
      <>
        <Field k="Supplier" v="Atlas Logistique SARL" />
        <Field k="Client" v="Numidia Retail SPA" />
        <Field k="Effective date" v="1 March 2026" />
        <Field k="Term" v="24 months" />
        <Field k="Payment" v="Net 60 days" />
        <Field k="Governing law" v="Algeria" />
      </>
    );
  if (step === 1)
    return (
      <>
        {[
          ["v3", "Signed copy", "14 Mar 2026", "a41f…9c2e"],
          ["v2", "Clause 9.1 revised", "11 Mar 2026", "7d03…b18a"],
          ["v1", "Uploaded draft", "6 Mar 2026", "3f9a…c217"],
        ].map(([v, label, date, hash], i) => (
          <div key={v} className="border-b border-[#eceef2] py-2.5 last:border-0">
            <div className="flex items-baseline justify-between gap-2">
              <p className="text-[12.5px] font-medium text-[#1d1f26]">
                <span className="mr-1.5 font-mono text-[11px] text-[#7a7d86]">{v}</span>
                {label}
              </p>
              {i === 0 && <span className="text-[10.5px] font-medium text-[#2f8a5f]">Current</span>}
            </div>
            <p className="mt-0.5 text-[11px] text-[#7a7d86]">
              {date}, <span className="font-mono text-[10.5px]">{hash}</span>
            </p>
          </div>
        ))}
      </>
    );
  if (step === 2)
    return (
      <>
        <div className="border-b border-[#eceef2] py-2.5">
          <p className="flex items-center gap-1.5 text-[11px] font-semibold text-[#b2432c]">
            <WarningCircleIcon size={13} weight="bold" /> High risk
          </p>
          <p className="mt-1 text-[12.5px] font-medium text-[#1d1f26]">Clause 4.2, Liability</p>
          <p className="mt-0.5 text-[11.5px] leading-snug text-[#5b5f6b]">No liability cap. Your policy requires a cap and a delay penalty</p>
        </div>
        {[
          ["Clause 3, Payment", "Matches your policy"],
          ["Clause 9.1, Governing law", "Matches your policy"],
        ].map(([t, d]) => (
          <div key={t} className="border-b border-[#eceef2] py-2.5 last:border-0">
            <p className="flex items-center gap-1.5 text-[11px] font-semibold text-[#2f8a5f]">
              <CheckCircleIcon size={13} weight="bold" /> Compliant
            </p>
            <p className="mt-1 text-[12.5px] font-medium text-[#1d1f26]">{t}</p>
            <p className="mt-0.5 text-[11.5px] text-[#5b5f6b]">{d}</p>
          </div>
        ))}
      </>
    );
  return (
    <div dir="rtl" lang="ar" className="text-right">
      <div className="border-b border-[#eceef2] py-2.5">
        <p className="text-[11px] text-[#7a7d86]">البند 4.2، المسؤولية</p>
        <p className="mt-1 text-[13px] leading-[1.85] text-[#1d1f26]">لا يتحمل المورد أي مسؤولية عن الخسائر الناتجة عن التأخير مهما كانت مدته أو سببه.</p>
      </div>
      <div className="py-2.5">
        <p className="text-[11px] text-[#7a7d86]">البند 9.1، القانون الواجب التطبيق</p>
        <p className="mt-1 text-[13px] leading-[1.85] text-[#1d1f26]">يخضع هذا العقد للقانون الجزائري وتختص محاكم الجزائر العاصمة بالنزاعات.</p>
      </div>
    </div>
  );
}

function Panel({ step }: { step: number }) {
  return (
    <div className="flex h-full flex-col">
      <div className="flex items-baseline justify-between gap-2 border-b border-[#e6e9ef] px-4 py-3">
        <p className="text-[12.5px] font-semibold text-[#1d1f26]">{PANEL[step].title}</p>
        <p className="text-[11px] text-[#7a7d86] tabular-nums">{PANEL[step].meta}</p>
      </div>
      <div className="flex-1 px-4 py-1">
        <Side step={step} />
      </div>
      <p className="border-t border-[#e6e9ef] px-4 py-2.5 text-[11px] text-[#7a7d86]">{PANEL[step].note}</p>
    </div>
  );
}

function Viewer({ step, animate = true }: { step: number; animate?: boolean }) {
  return (
    <figure className="overflow-hidden rounded-xl border border-[#d6dae3] bg-white shadow-[0_1px_2px_rgba(16,18,28,.05),0_28px_60px_-28px_rgba(31,41,72,.38)]">
      <figcaption className="flex h-11 items-center gap-2.5 border-b border-[#e6e9ef] px-4">
        <FileTextIcon size={16} className="text-[#5b5f6b]" />
        <span className="truncate text-[13px] font-medium text-[#1d1f26]">Supply_agreement_Atlas_v3.pdf</span>
        <span className="ml-auto flex shrink-0 items-center gap-4 text-[11.5px] whitespace-nowrap text-[#7a7d86] tabular-nums">
          <span>2 / 9</span>
          <span className="hidden h-3.5 w-px bg-[#e1e4ea] sm:block" />
          <span className="hidden sm:inline">100%</span>
        </span>
      </figcaption>
      <div className="grid sm:grid-cols-[minmax(0,1fr)_232px]">
        <div className="bg-[#eceef2] p-5">
          <Page step={step} />
        </div>
        <div className="border-t border-[#e6e9ef] sm:border-t-0 sm:border-l">
          {animate ? (
            <AnimatePresence mode="wait" initial={false}>
              <motion.div
                key={step}
                className="h-full"
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -4 }}
                transition={{ duration: 0.28, ease: EASE }}
              >
                <Panel step={step} />
              </motion.div>
            </AnimatePresence>
          ) : (
            <Panel step={step} />
          )}
        </div>
      </div>
    </figure>
  );
}

/* ---------- the section ---------- */

function Lifecycle() {
  const list = useRef<HTMLOListElement>(null);
  const reduce = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: list, offset: ["start center", "end center"] });
  // fraction of the rail between the first and last checkpoint
  const fill = useTransform(scrollYProgress, [0.5 / N, 1 - 0.5 / N], [0, 1], { clamp: true });
  const smooth = useSpring(fill, { stiffness: 140, damping: 26 });
  const [f, setF] = useState(0);
  useMotionValueEvent(fill, "change", setF);
  const active = Math.round(f * (N - 1));

  const go = (i: number) => {
    const el = list.current?.children[i] as HTMLElement | undefined;
    if (!el) return;
    const r = el.getBoundingClientRect();
    window.scrollTo({ top: scrollY + r.top + r.height / 2 - innerHeight / 2, behavior: reduce ? "auto" : "smooth" });
  };

  return (
    <div className="relative isolate mx-auto mt-24 max-w-[1120px] md:mt-32">
      {/* the folded glass behind this section is drawn by ProblemReview, so
          it runs on unbroken from the review above; this only lifts the
          paper behind the viewer so the contract stays easy to read */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-y-[-120px] left-1/2 -z-10 w-screen -translate-x-1/2 bg-[radial-gradient(42%_34%_at_62%_55%,rgba(247,249,252,.8),transparent_75%)]"
      />
      <motion.div
        initial={reduce ? false : { opacity: 0, y: 48 }}
        whileInView={{ opacity: 1, y: 0 }}
        viewport={{ once: true, amount: 0.6 }}
        transition={{ duration: 1, ease: EASE }}
        className="mx-auto max-w-3xl text-center"
      >
        <h2 className="text-3xl font-semibold tracking-[-0.02em] text-balance md:text-[44px] md:leading-tight">One platform, the whole lifecycle</h2>
        <p className="mt-3 text-base text-[#5b5f6b] text-pretty md:text-[17px]">
          Everything you need to extract, secure and understand a contract, without the busywork
        </p>
      </motion.div>

      <div className="mt-12 grid gap-10 md:mt-10 md:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] md:gap-16">
        <div className="relative">
          {/* the checkpoint rail: a straight hairline that fills as you read */}
          <div aria-hidden className="absolute top-[29vh] bottom-[29vh] left-[13px] hidden w-0.5 bg-[#e3e6ee] md:block">
            <motion.div className="h-full w-full origin-top bg-[#ff9500]" style={{ scaleY: reduce ? fill : smooth }} />
          </div>

          <ol ref={list}>
            {STEPS.map((s, i) => {
              const reached = f >= i / (N - 1) - 0.001;
              const on = i === active;
              return (
                <li key={s.title} className="relative py-8 md:flex md:min-h-[58vh] md:items-center md:py-0 md:pl-14">
                  <button
                    type="button"
                    onClick={() => go(i)}
                    aria-current={on ? "step" : undefined}
                    className="absolute top-1/2 left-0 hidden size-7 -translate-y-1/2 place-items-center rounded-[6px] border-2 bg-[#f7f9fc] text-[11px] font-semibold tabular-nums transition-colors duration-300 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#ff9500] md:grid"
                    style={{
                      borderColor: reached ? "#ff9500" : "#d5d9e2",
                      background: reached ? "#ff9500" : "#f7f9fc",
                      color: reached ? "#fff" : "#7a7d86",
                    }}
                  >
                    {i + 1}
                    <span className="sr-only">: {s.title}</span>
                  </button>
                  <div className={`transition-opacity duration-500 md:opacity-35 ${on ? "md:opacity-100" : ""}`}>
                    <h3 className="text-2xl font-semibold tracking-[-0.01em] text-[#0d0f14] md:text-[28px]">{s.title}</h3>
                    <p className="mt-3 max-w-sm text-base leading-relaxed text-[#5b5f6b]">{s.description}</p>
                    <div className="mt-6 md:hidden">
                      <Viewer step={i} animate={false} />
                    </div>
                  </div>
                </li>
              );
            })}
          </ol>
        </div>

        {/* one viewer, pinned at mid-screen; only what is marked on it changes */}
        <div className="hidden md:block">
          <div className="sticky top-[max(88px,calc(50vh-320px))]">
            <Viewer step={active} />
            <p className="mt-3 text-center text-xs text-[#7a7d86]">Example contract, for illustration</p>
          </div>
        </div>
      </div>
    </div>
  );
}

export default Lifecycle;

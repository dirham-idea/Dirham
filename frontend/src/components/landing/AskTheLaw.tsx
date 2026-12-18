import { useEffect, useRef, useState } from "react";
import { Link } from "@tanstack/react-router";
import { motion, useInView, useReducedMotion } from "motion/react";
import {
  ArrowRightIcon,
  BookOpenTextIcon,
  CircleNotchIcon,
  FileTextIcon,
  GavelIcon,
  ProhibitIcon,
  SealCheckIcon,
  WrenchIcon,
} from "@phosphor-icons/react";
import type { ChatCitation } from "@/actions/chat";
import { CitationText } from "@/components/ai-chat/citation-text";
import { fadeUp, viewport } from "./motion-variants";

/*
 * "Ask the law" (FR-LAW-17/18): a replay of a real answer the law assistant
 * gave on Brev, rendered with the app's own CitationText. The article text
 * is Loi 18-07 art. 44 as stored in the law library (copied from the JO),
 * and the page image is the real page 18 of JO n°34 of 10 June 2018,
 * rendered by the backend's jo_pages service with the quote highlighted.
 * Keep every word here something the product actually does.
 */

const QUESTION = "Peut-on transférer des données personnelles vers un pays étranger ?";
const QUOTE =
  "Le responsable d'un traitement ne peut transférer, les données à caractère personnel vers un Etat étranger, que sur autorisation de l'autorité nationale";
const MARKER = `[[DZ-LOI-18-07-art-44: « ${QUOTE} »]]`;
const ANSWER = `**Oui, sous conditions.** L'article 44 de la loi 18-07 dispose : ${MARKER}

Le pays de destination doit aussi assurer un niveau de protection suffisant, et le transfert est interdit dans tous les cas s'il peut porter atteinte à la sécurité publique.`;
const ARTICLE_TEXT =
  "Le responsable d'un traitement ne peut transférer, les données à caractère personnel vers un Etat étranger, que sur autorisation de l'autorité nationale, conformément aux dispositions de la présente loi et que si cet Etat assure un niveau de protection suffisant de la vie privée…";

const CITATION: ChatCitation = {
  marker: MARKER,
  id: "DZ-LOI-18-07-art-44",
  quote: QUOTE,
  verified: true,
  reason: null,
  source: { article_id: "DZ-LOI-18-07-art-44", article: "44", law_id: "DZ-LOI-18-07" },
};

// Where art. 44's highlight sits on the page image (fractions of its size).
const FOCUS = { x: 74, y: 20.5 };
const ZOOM = 2.2;

// The replay: 0 question, 1 tool call, 2 answer streaming, 3 citation
// checked, 4 source card, 5 the JO page opened.
const STEP_AT = [0, 700, 1500, 3300, 4100, 5200];

const POINTS = [
  {
    icon: BookOpenTextIcon,
    title: "Only the official text",
    text: "Answers come from the law library and the Journal Officiel, never from the model's memory. When the library does not cover a question, it says so.",
  },
  {
    icon: SealCheckIcon,
    title: "Every quote is checked",
    text: "A citation stays only if the article was found for this question and its words are in the official text. Anything else is shown as removed.",
  },
  {
    icon: FileTextIcon,
    title: "Open the real page",
    text: "Each article opens on its page of the Journal Officiel, as published on joradp.dz, with the quoted words highlighted.",
  },
];

function useReplay(start: boolean, reduce: boolean) {
  const [step, setStep] = useState(reduce ? 5 : -1);
  const [chars, setChars] = useState(reduce ? ANSWER.length : 0);
  useEffect(() => {
    if (!start || reduce) return;
    const timers = STEP_AT.map((at, i) => window.setTimeout(() => setStep(i), at));
    return () => timers.forEach(clearTimeout);
  }, [start, reduce]);
  // The answer streams in like the real chat does, a few characters a tick.
  useEffect(() => {
    if (reduce || step < 2 || chars >= ANSWER.length) return;
    const t = window.setTimeout(() => setChars((c) => Math.min(ANSWER.length, c + 9)), 18);
    return () => clearTimeout(t);
  }, [step, chars, reduce]);
  return { step, chars };
}

function streamed(chars: number): string {
  // Never show half a citation marker: a marker appears whole or not at all.
  const text = ANSWER.slice(0, chars);
  const open = text.lastIndexOf("[[");
  return open >= 0 && text.indexOf("]]", open) < 0 ? `${text.slice(0, open)}[[DZ-LOI-18-07-art-44]]` : text;
}

function ChatReplay({ step, chars }: { step: number; chars: number }) {
  const checking = step < 3;
  return (
    <div className="relative rounded-2xl border border-[#d6dae3] bg-[#eff2f9] p-4 pb-12 shadow-[0_1px_2px_rgba(16,18,28,.05),0_28px_60px_-28px_rgba(31,41,72,.38)] md:p-5 md:pb-14">
      <div className="mb-4 flex items-center justify-between">
        <p className="flex items-center gap-2 text-[13px] font-semibold text-[#1d1f26]">
          <BookOpenTextIcon size={16} className="text-[#ca3500]" />
          Ask the law
        </p>
        <span className="flex gap-1.5 text-[11px] text-[#7a7d86]">
          <span className="rounded-full border border-[#e3e6ee] bg-white px-2 py-0.5" lang="ar">العربية</span>
          <span className="rounded-full border border-[#e3e6ee] bg-white px-2 py-0.5">Français</span>
          <span className="rounded-full border border-[#e3e6ee] bg-white px-2 py-0.5">English</span>
        </span>
      </div>

      {/* Every part is laid out from the start and only fades in, so the
          section keeps its final height while the replay plays. */}
      <div className="space-y-3">
        <motion.div
          initial={false}
          animate={step >= 0 ? { opacity: 1, x: 0 } : { opacity: 0, x: 16 }}
          className="ml-auto w-fit max-w-[85%] rounded-2xl bg-primary px-4 py-2 text-[13.5px] text-primary-foreground"
        >
          {QUESTION}
        </motion.div>

        <motion.div
          initial={false}
          animate={step >= 1 ? { opacity: 1, x: 0 } : { opacity: 0, x: -16 }}
          className="flex gap-2.5"
        >
          <img src="/logo-square.svg" alt="" className="size-7 shrink-0" />
          <div className="min-w-0 flex-1 rounded-2xl border border-[#eceef2] bg-white px-4 py-3">
            <p className="mb-2 flex items-center gap-1.5 text-[11.5px] text-[#7a7d86]">
              <WrenchIcon size={12} />
              Searching the law library
              {step < 2 && <CircleNotchIcon size={12} className="animate-spin" />}
            </p>
            <div className="grid text-[13.5px] text-[#2a2c33] *:col-start-1 *:row-start-1">
              {/* The full answer holds the space; the streamed copy sits on it. */}
              <div aria-hidden className="invisible">
                <CitationText text={ANSWER} citations={[CITATION]} checking={false} />
              </div>
              {step >= 2 && (
                <div>
                  <CitationText
                    text={streamed(chars)}
                    citations={checking ? undefined : [CITATION]}
                    checking={checking}
                  />
                </div>
              )}
            </div>

            <motion.div
              initial={false}
              animate={step >= 4 ? { opacity: 1, y: 0 } : { opacity: 0, y: 8 }}
              className="mt-3 space-y-1.5 rounded-lg border border-[#eceef2] bg-[#fafbfd] p-3"
            >
              <p className="flex items-center gap-1.5 text-[12px] font-semibold text-[#1d1f26]">
                <span className="grid size-4 place-items-center rounded bg-orange-500/10 text-[10px] text-orange-700">1</span>
                <GavelIcon size={13} className="text-[#ca3500]" />
                Article 44 — Loi 18-07
              </p>
              <p className="line-clamp-2 text-[11.5px] leading-relaxed text-[#6b6e78]">{ARTICLE_TEXT}</p>
              <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] font-medium">
                <span className={`inline-flex items-center gap-1 whitespace-nowrap text-primary ${step === 4 ? "animate-pulse" : ""}`}>
                  <FileTextIcon size={12} />
                  View the page
                </span>
                <span className="text-[#9a9ca4]">JO n°34 du 10 juin 2018</span>
              </p>
            </motion.div>

            <p className={`mt-2 text-[10.5px] text-[#9a9ca4] transition-opacity duration-500 ${step >= 3 ? "opacity-100" : "opacity-0"}`}>
              Decision support, not legal advice. A qualified lawyer makes the decision for your case.
            </p>
          </div>
        </motion.div>
      </div>
    </div>
  );
}

function JoPage({ open, reduce }: { open: boolean; reduce: boolean }) {
  // Whole page first, the zoom a moment after the page has opened.
  const [zoomed, setZoomed] = useState(reduce && open);
  useEffect(() => {
    if (!open) return setZoomed(false);
    if (reduce) return setZoomed(true);
    const t = window.setTimeout(() => setZoomed(true), 1100);
    return () => clearTimeout(t);
  }, [open, reduce]);
  return (
    <motion.figure
      initial={false}
      animate={open ? { opacity: 1, y: 0, rotate: 0 } : { opacity: 0, y: 24, rotate: 2 }}
      transition={{ duration: reduce ? 0 : 0.7, ease: [0.22, 1, 0.36, 1] }}
      className="overflow-hidden rounded-xl border border-[#d6dae3] bg-white shadow-[0_30px_70px_-30px_rgba(31,41,72,.55)]"
      aria-hidden={!open}
    >
      <figcaption className="flex items-center justify-between gap-2 border-b border-[#eceef2] px-3.5 py-2.5">
        <span className="flex items-center gap-1.5 text-[12px] font-semibold text-[#1d1f26]">
          <FileTextIcon size={14} className="text-[#ca3500]" />
          Journal Officiel n°34, page 18
        </span>
        <span className="text-[10.5px] text-[#7a7d86]">joradp.dz</span>
      </figcaption>
      <div className="relative h-[210px] overflow-hidden bg-[#f6f7fa] md:h-[240px]">
        {/* Opens on the whole page, then zooms onto the highlight: `top` is a
            share of the frame's height, `y` a share of the image's own. */}
        <motion.img
          src="/landing/jo-2018-34-p18.webp"
          alt="Page 18 of the Journal Officiel n°34 of 10 June 2018, with article 44 of Law 18-07 highlighted"
          className="absolute max-w-none"
          initial={false}
          animate={
            zoomed
              ? { width: `${ZOOM * 100}%`, left: `${50 - FOCUS.x * ZOOM}%`, top: "42%", y: `-${FOCUS.y}%` }
              : { width: "100%", left: "0%", top: "0%", y: "0%" }
          }
          transition={{ duration: reduce ? 0 : 1.3, ease: [0.22, 1, 0.36, 1] }}
          loading="lazy"
          decoding="async"
        />
      </div>
    </motion.figure>
  );
}

function AskTheLaw() {
  const reduce = useReducedMotion() ?? false;
  const stage = useRef<HTMLDivElement>(null);
  const inView = useInView(stage, { once: true, amount: 0.45 });
  const { step, chars } = useReplay(inView, reduce);

  return (
    <section id="ask-the-law" className="relative isolate w-full scroll-mt-24 overflow-clip px-4 py-20 md:py-28">
      <div className="mx-auto grid max-w-6xl items-center gap-12 lg:grid-cols-[0.9fr_1.1fr] lg:gap-14">
        <motion.div initial="hidden" whileInView="visible" viewport={viewport} variants={fadeUp} className="space-y-7">
          <div className="space-y-4">
            <p className="text-[13px] font-semibold tracking-wide text-[#ca3500] uppercase">Ask the law</p>
            <h2 className="text-3xl font-semibold tracking-[-0.02em] text-balance md:text-[44px] md:leading-tight">
              Ask a question about Algerian law. Get the article, word for word.
            </h2>
            <p className="text-base text-pretty text-[#5b5f6b] md:text-[17px]">
              The same assistant that knows your contracts answers any question about Algerian law. Ask in Arabic,
              French or English; it answers with the articles that apply and quotes them from the Journal Officiel.
            </p>
          </div>
          <ul className="space-y-4">
            {POINTS.map(({ icon: Icon, title, text }) => (
              <li key={title} className="flex gap-3.5">
                <span className="grid size-9 shrink-0 place-items-center rounded-md bg-[#15171c] text-white">
                  <Icon size={17} />
                </span>
                <div>
                  <p className="text-[15px] font-medium text-[#1d1f26]">{title}</p>
                  <p className="mt-0.5 text-[14px] leading-relaxed text-pretty text-[#5b5f6b]">{text}</p>
                </div>
              </li>
            ))}
          </ul>
          <div className="flex flex-wrap items-center gap-3">
            <Link
              to="/register"
              className="inline-flex items-center gap-2 rounded-full bg-primary px-5 py-2.5 text-sm font-semibold text-zinc-950 transition-colors hover:bg-primary/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
            >
              Ask your question
              <ArrowRightIcon size={15} weight="bold" />
            </Link>
            <p className="flex items-center gap-1.5 text-[12.5px] text-[#7a7d86]">
              <ProhibitIcon size={13} className="text-[#c10007]" />A quote that is not in the article is removed, visibly.
            </p>
          </div>
        </motion.div>

        <div ref={stage} className="relative">
          <ChatReplay step={step} chars={chars} />
          {/* The page lands under the answer, over the chat's bottom edge only,
              so the quote and its source card stay readable. */}
          <div className="relative z-10 -mt-8 ml-auto w-[92%] md:-mt-10 md:w-[78%] lg:-mr-8">
            <JoPage open={step >= 5} reduce={reduce} />
          </div>
        </div>
      </div>
    </section>
  );
}

export default AskTheLaw;

import { Link } from "@tanstack/react-router";
import { motion, useReducedMotion } from "motion/react";
import { ArrowRightIcon, CheckIcon } from "@phosphor-icons/react";

/*
 * The hero is the law itself: the real page 18 of the Journal Officiel n°34
 * of 10 June 2018 (rendered by the backend's jo_pages service, the quote of
 * Loi 18-07 art. 44 highlighted), next to what Derham does with it. Nothing
 * here is invented: the quote in the badge is the article's own words.
 */

const EASE = [0.22, 1, 0.36, 1] as const;

// Where art. 44's highlight sits on the page image, as shares of its size,
// measured from the image's highlight pixels.
const HIGHLIGHT = { left: "51%", top: "17.9%", width: "41.6%", height: "4.2%" };

const SERVICES = [
  { n: "I.", title: "Contract review", text: "clause by clause", href: "#how-it-works" },
  { n: "II.", title: "Ask the law", text: "in Arabic, French or English", href: "#ask-the-law" },
  { n: "III.", title: "Lawyers", text: "by area of law and wilaya", href: "#lawyers" },
];

function Hero() {
  const reduce = useReducedMotion() ?? false;
  const rise = (delay: number) =>
    reduce
      ? {}
      : {
          initial: { opacity: 0, y: 18 },
          animate: { opacity: 1, y: 0 },
          transition: { duration: 0.7, delay, ease: EASE },
        };

  return (
    // Pulled up under the sticky navbar, which turns dark while it is over
    // the hero (Navbar watches #hero).
    <section
      id="hero"
      className="relative isolate -mt-[84px] overflow-hidden bg-[#121318] px-4 pt-[84px] text-[#f3f1ec] md:-mt-24 md:px-16 md:pt-24"
    >
      {/* One warm light behind the page, and a hairline rule at the top of
          the content, like a journal's masthead. */}
      <div
        aria-hidden
        className="absolute top-1/3 right-[-10%] -z-10 h-[720px] w-[900px] bg-[radial-gradient(closest-side,rgba(255,149,0,.16),rgba(255,149,0,0))]"
      />

      <div className="mx-auto grid max-w-6xl items-stretch gap-12 border-t border-white/10 lg:grid-cols-[1.1fr_0.9fr]">
        <div className="flex flex-col gap-8 pt-14 pb-4 md:pt-20 lg:pb-24">
          <motion.p {...rise(0)} className="font-serif text-[15px] tracking-[0.02em] text-[#9a9ca4]">
            République Algérienne · Journal Officiel · <span className="whitespace-nowrap">Loi n° 18-07, art. 44</span>
          </motion.p>

          <motion.h1
            {...rise(0.08)}
            className="font-serif text-[46px] leading-[1.02] font-medium tracking-[-0.025em] text-balance sm:text-6xl lg:text-[76px]"
          >
            Read every clause against <em className="text-[#ffb54b]">the law itself.</em>
          </motion.h1>

          <motion.p {...rise(0.16)} className="max-w-xl text-lg leading-relaxed text-pretty text-[#b9bbc3]">
            Derham reads your contracts, answers your questions and points you to a lawyer, always from the official
            text of Algerian law, quoted and linked to its page.
          </motion.p>

          <motion.div {...rise(0.24)} className="flex flex-wrap items-center gap-4">
            <Link
              to="/dashboard"
              className="group inline-flex h-12 items-center gap-2.5 rounded-xl bg-primary px-6 text-[15px] font-bold text-[#15171c] transition-colors hover:bg-[#ffa726] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
            >
              Check a contract
              <ArrowRightIcon size={16} weight="bold" className="transition-transform group-hover:translate-x-1" />
            </Link>
            <Link
              to="/law-assistant"
              className="inline-flex h-12 items-center px-2 text-[15px] font-semibold underline decoration-white/40 underline-offset-[6px] transition-colors hover:text-[#ffb54b] hover:decoration-[#ffb54b] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
            >
              Ask a question
            </Link>
          </motion.div>

          <motion.ol
            {...rise(0.32)}
            className="mt-2 grid max-w-xl grid-cols-3 gap-5 border-t border-white/10 pt-6"
            aria-label="Services"
          >
            {SERVICES.map((s) => (
              <li key={s.n}>
                <a
                  href={s.href}
                  className="group flex flex-col gap-1 rounded-md focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-primary"
                >
                  <span className="font-serif text-[15px] text-[#ffb54b]">{s.n}</span>
                  <span className="text-[14.5px] font-semibold transition-colors group-hover:text-[#ffb54b]">
                    {s.title}
                  </span>
                  <span className="text-[13px] leading-snug text-[#9a9ca4]">{s.text}</span>
                </a>
              </li>
            ))}
          </motion.ol>
        </div>

        <JournalPage reduce={reduce} />
      </div>
    </section>
  );
}

function JournalPage({ reduce }: { reduce: boolean }) {
  return (
    <div className="relative -mx-4 h-[420px] sm:h-[520px] md:mx-0 lg:h-auto lg:min-h-[600px]">
      <motion.figure
        initial={reduce ? false : { opacity: 0, y: 60, rotate: 1 }}
        animate={{ opacity: 1, y: 0, rotate: -3 }}
        transition={{ duration: 1.1, delay: 0.2, ease: EASE }}
        className="absolute top-8 left-[8%] w-[92%] origin-top-left sm:left-[12%] sm:w-[80%] lg:top-14 lg:left-[6%] lg:w-full"
      >
        <img
          src="/landing/jo-2018-34-p18.webp"
          alt="Page 18 of the Journal Officiel n°34 of 10 June 2018, with article 44 of Law 18-07 highlighted"
          width={1428}
          height={2021}
          fetchPriority="high"
          className="block w-full rounded-[3px] shadow-[0_40px_90px_rgba(0,0,0,.6)]"
        />
        {/* The check finding the quote: a ring that settles on art. 44. */}
        <motion.span
          aria-hidden
          initial={reduce ? false : { opacity: 0, scale: 1.25 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.6, delay: 1.2, ease: EASE }}
          className="absolute rounded-[3px] ring-2 ring-[#ff9500] ring-offset-2 ring-offset-transparent"
          style={HIGHLIGHT}
        />
      </motion.figure>

      <motion.div
        initial={reduce ? false : { opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.6, delay: 1.45, ease: EASE }}
        className="absolute bottom-10 left-4 max-w-[300px] rounded-2xl border border-[#3a3d47] bg-[#1d1f26] px-4.5 py-4 shadow-[0_24px_50px_rgba(0,0,0,.5)] md:left-0 lg:bottom-16"
      >
        <p className="flex items-center gap-2 text-[12.5px] font-semibold text-[#7fd1a7]">
          <CheckIcon size={14} weight="bold" />
          Quote found in the official text
        </p>
        <p className="mt-2 font-serif text-[14px] leading-normal text-[#e4e2dc]">
          « … que sur autorisation de l'autorité nationale »
        </p>
      </motion.div>
    </div>
  );
}

export default Hero;

import { useEffect, useRef, useState, type CSSProperties, type RefObject } from "react";
import { motion } from "motion/react";
import {
  WarningCircleIcon,
  WarningIcon,
  CheckCircleIcon,
  type Icon,
} from "@phosphor-icons/react";
import Coin3D from "./Coin3D";
import Lifecycle from "./Lifecycle";
import { GlassFold } from "@/components/ui/glass-fold";
import { fadeUp, viewport } from "./motion-variants";
import "./problem-review.css";

// The section is one review, told as a picture: the three problems arrive as
// case files, Derham (the coin) reads them, and the result comes back out,
// findings to the left and cleared items to the right. The stage is laid out
// on a fixed 1200 x 720 board and scaled to fit, so every path stays exact.
const W = 1200;
const H = 720;
const CX = 600;
const CY = 495;
const CYCLE = 8;

type CaseFile = { id: string; x: number; y: number; r: number; title: string; body: string };
const CASES: CaseFile[] = [
  { id: "01", x: 371, y: 167, r: -7, title: "Hours lost to manual review", body: "Teams spend days combing through PDFs to find a single clause" },
  { id: "02", x: 600, y: 95, r: 0, title: "Risky terms hide in plain sight", body: "Unfavourable clauses and missing protections go unnoticed" },
  { id: "03", x: 829, y: 167, r: 7, title: "Compliance gaps surface too late", body: "Policy violations stay hidden until an audit or a dispute" },
];

type Tone = "risk" | "warn" | "ok";
type Result = { title: string; detail: string; tone: Tone };
const FINDINGS: Result[] = [
  { title: "Clause 4.2", detail: "Liability cap missing", tone: "risk" },
  { title: "Clause 9.1", detail: "Jurisdiction unclear", tone: "warn" },
  { title: "Clause 12", detail: "Termination notice too short", tone: "warn" },
];
const CLEARED: Result[] = [
  { title: "Payment terms", detail: "Matches your policy", tone: "ok" },
  { title: "Data protection", detail: "Matches your policy", tone: "ok" },
  { title: "Signature block", detail: "Complete", tone: "ok" },
];
// Each result reads as an annotation on the contract: a tinted card in its
// severity colour, an icon, the clause and a short verdict.
const TONE: Record<Tone, { icon: Icon; label: string; card: string; badge: string; ink: string }> = {
  risk: {
    icon: WarningCircleIcon,
    label: "High risk",
    card: "border-[#f1d3cd] bg-[linear-gradient(180deg,#fffaf9,#fff1ee)]",
    badge: "bg-[#fde4df] text-[#a1271a]",
    ink: "text-[#b42318]",
  },
  warn: {
    icon: WarningIcon,
    label: "Review",
    card: "border-[#f1dfc4] bg-[linear-gradient(180deg,#fffcf7,#fff5e8)]",
    badge: "bg-[#fdebd0] text-[#93400a]",
    ink: "text-[#b54708]",
  },
  ok: {
    icon: CheckCircleIcon,
    label: "Clear",
    card: "border-[#cfe6d9] bg-[linear-gradient(180deg,#f9fdfb,#eef8f2)]",
    badge: "bg-[#d9f0e3] text-[#05603a]",
    ink: "text-[#067647]",
  },
};

const RESULT_X = { left: 180, right: W - 180 };
const RESULT_Y = [430, 494, 558];

const inPath = (c: CaseFile) =>
  c.r === 0 ? `M${c.x} ${c.y + 80} L${CX} ${CY}` : `M${c.x} ${c.y + 80} Q${c.x} ${CY - 40} ${CX} ${CY}`;
const docPath = (c: CaseFile) =>
  c.r === 0 ? `M${c.x} ${c.y + 30} L${CX} ${CY}` : `M${c.x} ${c.y + 30} L${c.x} ${c.y + 80} Q${c.x} ${CY - 40} ${CX} ${CY}`;
const outPath = (x: number, y: number) => `M${CX} ${CY} Q${(CX + x) / 2} ${y} ${x} ${y}`;


function useFitScale(width: number) {
  const ref = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(1);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setScale(Math.min(1, e.contentRect.width / width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, [width]);
  return { ref, scale };
}

// A manila case folder: back panel with its tab, two typed sheets peeking
// out, and a slightly slanted front pocket that carries the printed label.
// Panels share a fine paper grain so they read as card stock, not flat fills.
const GRAIN =
  "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='120' height='120'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='2' stitchTiles='stitch'/%3E%3CfeColorMatrix values='0 0 0 0 .35 0 0 0 0 .27 0 0 0 0 .12 0 0 0 .22 0'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E\")";
const TYPED = "repeating-linear-gradient(180deg,transparent 0 6px,#d3d6dd 6px 7px)";

function Folder({ c, i }: { c: CaseFile; i: number }) {
  return (
    <article
      className="pr-folder absolute z-[3] h-[200px] w-[236px]"
      style={{ left: c.x, top: c.y, "--r": `${c.r}deg`, "--i": i } as CSSProperties}
    >
      <div className="pr-folder-in absolute inset-0 drop-shadow-[0_18px_22px_rgba(40,32,16,.16)]">
        {/* back panel and tab */}
        <div
          className="absolute top-0 left-3 flex h-6 w-24 items-center justify-center rounded-t-md bg-[#dcc48f] shadow-[inset_0_1px_0_rgba(255,255,255,.45)]"
          style={{ backgroundImage: GRAIN }}
        >
          <span className="rounded-[2px] bg-[#fbfaf6] px-1.5 py-px text-[10px] font-semibold text-[#3a3324] tabular-nums shadow-[0_0_0_1px_rgba(58,51,36,.12)]">
            Case {c.id}
          </span>
        </div>
        <div
          className="absolute inset-x-0 top-5 bottom-0 rounded-[2px_8px_8px_8px] bg-[linear-gradient(180deg,#e3cd99,#d6bd85)] shadow-[inset_0_1px_0_rgba(255,255,255,.5)]"
          style={{ backgroundImage: `${GRAIN}, linear-gradient(180deg,#e3cd99,#d6bd85)` }}
        />
        {/* sheets inside */}
        <div className="absolute top-[34px] right-5 left-6 h-24 rotate-[1.6deg] rounded-[2px] bg-[#f3f1ea] shadow-[0_1px_2px_rgba(0,0,0,.12)]" />
        <div className="absolute top-[30px] right-7 left-4 h-24 -rotate-[0.8deg] rounded-[2px] bg-white px-3 pt-2.5 shadow-[0_1px_3px_rgba(0,0,0,.14)]">
          <div className="h-[22px] w-[62%]" style={{ backgroundImage: TYPED }} />
        </div>
        {/* front pocket with the printed label */}
        <div
          className="absolute inset-x-0 top-[58px] bottom-0 rounded-b-lg bg-[linear-gradient(180deg,#e8d3a2,#d9c08a)] shadow-[inset_0_1px_0_rgba(255,255,255,.65),inset_0_-1px_0_rgba(90,70,30,.15)] [clip-path:polygon(0_10px,100%_0,100%_100%,0_100%)]"
          style={{ backgroundImage: `${GRAIN}, linear-gradient(180deg,#e8d3a2,#d9c08a)` }}
        >
          <div className="absolute top-6 right-4 left-4 rounded-[3px] bg-[#fdfcf8] px-3 py-2.5 shadow-[0_0_0_1px_rgba(58,51,36,.10),0_1px_2px_rgba(58,51,36,.08)]">
            <h3 className="text-[13px] leading-snug font-semibold text-[#1d1b16]">{c.title}</h3>
            <p className="mt-1 text-[11.5px] leading-snug text-[#5d5848]">{c.body}</p>
          </div>
          <span className="pr-open absolute right-4 bottom-2.5 rounded-[3px] border-[1.5px] border-[#b3361b]/70 px-1.5 text-[10px] leading-4 font-bold text-[#b3361b]/80 mix-blend-multiply">
            Open
          </span>
          <span className="pr-done absolute right-4 bottom-2.5 rounded-[3px] border-[1.5px] border-[#1f6b47]/75 px-1.5 text-[10px] leading-4 font-bold text-[#1f6b47]/85 mix-blend-multiply">
            Reviewed
          </span>
        </div>
      </div>
    </article>
  );
}

function ResultCard({ r, x, y, k }: { r: Result; x: number; y: number; k: number }) {
  const t = TONE[r.tone];
  const style = { offsetPath: `path("${outPath(x, y)}")`, "--k": k } as CSSProperties;
  return (
    <div
      className={`pr-out absolute top-0 left-0 z-[4] flex w-[248px] items-center gap-3 rounded-xl border px-3 py-2.5 shadow-[0_1px_2px_rgba(16,18,28,.05),0_10px_22px_-10px_rgba(16,18,28,.18)] ${t.card}`}
      style={style}
    >
      <span className={`grid size-8 shrink-0 place-items-center rounded-lg bg-white/80 shadow-[0_0_0_1px_rgba(16,18,28,.06)] ${t.ink}`}>
        <t.icon size={17} weight="duotone" />
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex items-center justify-between gap-2">
          <b className="truncate text-[13px] font-semibold text-foreground">{r.title}</b>
          <span className={`shrink-0 rounded-full px-1.5 py-px text-[10px] font-semibold ${t.badge}`}>{t.label}</span>
        </div>
        <p className="mt-0.5 truncate text-xs text-[#5b5f6b]">{r.detail}</p>
      </div>
    </div>
  );
}

// First time the stage scrolls into view: the folders ease in, then the
// lines to the coin draw themselves, then the review loop starts. Until
// then every loop animation waits paused at its first frame, so they all
// start on the same tick and stay in step.
const INTRO_MS = 2000;
function useStagePhase(target: RefObject<HTMLElement | null>) {
  const [phase, setPhase] = useState<"idle" | "intro" | "live">("idle");
  useEffect(() => {
    const el = target.current;
    if (!el) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setPhase("live");
      return;
    }
    let timer: number | undefined;
    const io = new IntersectionObserver(
      ([e]) => {
        if (!e.isIntersecting) return;
        io.disconnect();
        setPhase("intro");
        timer = window.setTimeout(() => setPhase("live"), INTRO_MS);
      },
      { threshold: 0.35 },
    );
    io.observe(el);
    return () => {
      io.disconnect();
      window.clearTimeout(timer);
    };
  }, [target]);
  return phase;
}

function ReviewStage() {
  const { ref, scale } = useFitScale(W);
  const phase = useStagePhase(ref);
  return (
    <div ref={ref} className="relative mx-auto hidden w-full max-w-[1200px] md:block" style={{ height: H * scale }}>
      <div data-phase={phase} className="pr-stage absolute top-0 left-0 origin-top-left" style={{ width: W, height: H, transform: `scale(${scale})` }}>
        {/* engraved rings and a soft warm light behind the coin */}
        <svg aria-hidden className="absolute inset-0 overflow-visible" width={W} height={H}>
          <defs>
            <radialGradient id="pr-glow">
              <stop offset="0" stopColor="#ffaa32" stopOpacity=".22" />
              <stop offset=".6" stopColor="#ffaa32" stopOpacity=".06" />
              <stop offset="1" stopColor="#ffaa32" stopOpacity="0" />
            </radialGradient>
          </defs>
          <circle cx={CX} cy={CY} r={240} fill="url(#pr-glow)" />
          {[150, 205].map((r) => (
            <circle key={r} cx={CX} cy={CY} r={r} fill="none" stroke="#8a8f9c" strokeOpacity={0.22} strokeWidth={1} />
          ))}
          {CASES.map((c, i) => (
            <g key={c.id}>
              <path
                d={inPath(c)}
                pathLength={100}
                fill="none"
                stroke="#8a8f9c"
                strokeOpacity={0.45}
                className="pr-rail pr-rail-in"
                style={{ "--i": i } as CSSProperties}
              />
              <path d={inPath(c)} pathLength={100} fill="none" stroke="#ff9500" strokeWidth={1.5} strokeLinecap="round" className="pr-trail pr-trail-in" style={{ "--i": i } as CSSProperties} />
            </g>
          ))}
          {(["left", "right"] as const).flatMap((side) =>
            RESULT_Y.map((y, k) => (
              <g key={side + y}>
                <path
                  d={outPath(RESULT_X[side], y)}
                  pathLength={100}
                  fill="none"
                  stroke={side === "left" ? "#c2553f" : "#2f8a5f"}
                  strokeOpacity={0.35}
                  className="pr-rail pr-rail-out"
                  style={{ "--k": k } as CSSProperties}
                />
                <path
                  d={outPath(RESULT_X[side], y)}
                  pathLength={100}
                  fill="none"
                  stroke="#ff9500"
                  strokeWidth={1.5}
                  strokeLinecap="round"
                  className="pr-trail pr-trail-out"
                  style={{ "--k": k } as CSSProperties}
                />
              </g>
            )),
          )}
        </svg>

        {/* the coin on its plinth */}
        <div aria-hidden className="absolute z-[1]" style={{ left: CX - 130, top: CY - 130, width: 260, height: 260 }}>
          <span className="pr-pulse absolute inset-[30px] rounded-full border border-primary/60" />
          <span className="pr-arc absolute inset-0 rounded-full border-2 border-transparent border-t-primary" />
          <span className="absolute inset-x-6 bottom-1 h-12 rounded-[50%] border border-white/25 bg-[radial-gradient(60%_70%_at_50%_20%,rgba(255,170,60,.45),transparent_70%),linear-gradient(180deg,#e6eaf1,#aab3c3_55%,#7d889c)] shadow-[inset_0_1px_0_rgba(255,255,255,.9),inset_0_-2px_0_rgba(0,0,0,.18),0_18px_30px_rgba(0,0,0,.45)]" />
          <span className="absolute inset-x-10 bottom-5 h-8 rounded-[50%] bg-[radial-gradient(closest-side,rgba(16,18,28,.28),transparent)]" />
          <div className="absolute top-6 left-1/2 -translate-x-1/2">
            <Coin3D size={200} cycle={CYCLE} sheen={false} />
          </div>
        </div>

        {CASES.map((c, i) => (
          <Folder key={c.id} c={c} i={i} />
        ))}

        {/* one sheet slides out of each folder at the same moment */}
        {CASES.map((c) => (
          <span
            key={`doc${c.id}`}
            aria-hidden
            className="pr-doc absolute top-0 left-0 z-[2] -mt-4 -ml-3 h-8 w-6 rounded-[2px] bg-white px-1 pt-1.5 shadow-[0_0_0_1px_rgba(16,18,28,.10),0_8px_14px_rgba(16,18,28,.16)]"
            style={{ offsetPath: `path("${docPath(c)}")`, "--d": `${CASES.indexOf(c) * 0.3}s` } as CSSProperties}
          >
            <span className="block h-[15px] w-full" style={{ backgroundImage: "repeating-linear-gradient(180deg,transparent 0 3px,#c9cdd6 3px 4px)" }} />
            <span className="mt-1 block h-px w-2/3 bg-primary" />
          </span>
        ))}

        <p className="pr-show absolute text-[13px] font-medium text-[#45474f]" style={{ left: RESULT_X.left - 110, top: RESULT_Y[0] - 54 }}>
          Findings
        </p>
        <p className="pr-show absolute text-right text-[13px] font-medium text-[#45474f]" style={{ right: W - RESULT_X.right - 110, top: RESULT_Y[0] - 54 }}>
          Cleared
        </p>
        {FINDINGS.map((r, k) => (
          <ResultCard key={r.title} r={r} x={RESULT_X.left} y={RESULT_Y[k]} k={k} />
        ))}
        {CLEARED.map((r, k) => (
          <ResultCard key={r.title} r={r} x={RESULT_X.right} y={RESULT_Y[k]} k={k} />
        ))}
        <p className="pr-show absolute inset-x-0 text-center text-xs font-medium text-[#5c4a24]" style={{ top: H - 30 }}>
          Example review, for illustration
        </p>
      </div>
    </div>
  );
}

// Small screens get the same story as a still list instead of a scaled board.
function ReviewList() {
  return (
    <div className="mx-auto flex max-w-md flex-col gap-3 md:hidden">
      {CASES.map((c) => (
        <div key={c.id} className="rounded-xl border border-[#e3e6ee] bg-[#fdfcf7] p-4">
          <p className="text-xs font-semibold text-[#566074] tabular-nums">Case {c.id}</p>
          <h3 className="mt-1 text-base font-semibold">{c.title}</h3>
          <p className="mt-1 text-sm text-[#555a66]">{c.body}</p>
        </div>
      ))}
    </div>
  );
}

function ProblemReview() {
  return (
    <section id="features" className="relative isolate scroll-mt-24 overflow-clip px-4 pb-24">
      {/* one field of folded amber glass behind the review and the lifecycle
          below it: heavy yellow under the heading, lighter as the page goes
          on, fading into the page at both ends so no edge shows */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-y-0 left-1/2 -z-10 w-screen -translate-x-1/2 isolate mask-[linear-gradient(transparent,#000_220px,#000_calc(100%-260px),transparent)]"
      >
        <div className="absolute inset-0 bg-[linear-gradient(180deg,#ffc94d_0px,#ffd56e_700px,#ffe7a8_1300px,#fff3d6_1900px,#f4f2ec_2600px,#eff2f9_100%)]" />
        {/* the shader only adds light, so it is drawn dark and inverted; the
            multiply blend lets its pale ground take the yellow beneath while
            the creases print as deeper amber. Pinned to the viewport so one
            screen-sized canvas covers the whole run */}
        <div className="absolute inset-0 mix-blend-multiply">
          <div className="sticky top-0 h-screen">
            <GlassFold
              color1="#0a4dbd"
              color2="#0e0d0b"
              color3="#0066ff"
              speed={0.3}
              scale={0.8}
              noise={0}
              className="absolute inset-0 opacity-55 [filter:invert(1)]"
            />
          </div>
        </div>
      </div>

      <div className="relative pt-24 pb-12 md:pt-32 md:pb-14">
        <motion.header
          initial="hidden"
          whileInView="visible"
          viewport={viewport}
          variants={fadeUp}
          className="mx-auto max-w-3xl text-center"
        >
          <h2 className="text-3xl font-semibold tracking-[-0.02em] text-balance text-[#14110a] md:text-[44px] md:leading-tight">
            Where contract review breaks down
          </h2>
          <p className="mt-3 text-base text-[#4a3d22] text-pretty md:text-[17px]">
            Derham reads every file against your policies and flags what needs attention
          </p>
        </motion.header>

        <div className="mt-12 md:mt-16">
          <ReviewStage />
          <ReviewList />
        </div>
      </div>

      <Lifecycle />
    </section>
  );
}

export default ProblemReview;

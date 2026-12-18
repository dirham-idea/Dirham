import {
  CheckIcon,
  FileTextIcon,
  LockSimpleIcon,
  MinusIcon,
  WarningIcon,
} from "@phosphor-icons/react";
import { AnimatePresence, motion, useInView, useReducedMotion } from "motion/react";
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { fadeUp, viewport } from "./motion-variants";

/*
 * One clause followed through the real review pipeline: read, match against
 * policies and law, keep only law in force, run the exact number rules,
 * check every quote, decide. Three example clauses take different paths, and
 * the outage switch shows that a check which cannot reach the law database
 * fails openly instead of passing.
 */

const EASE = [0.22, 1, 0.36, 1] as const;
const STEP_MS = 2600;
const SKIP_MS = 900;
const HOLD_MS = 5200;

type ScenarioId = "liability" | "notice" | "law";
type State = "waiting" | "running" | "done" | "failed" | "skipped";

type Article = { name: string; status: "force" | "amended" | "repealed" };

type Scenario = {
  label: string;
  no: string;
  title: string;
  text: string;
  policyScores: number[];
  lawScores: number[];
  policies: string[];
  laws: string[];
  articles: Article[];
  rule?: { name: string; clause: number; limit: number; unit: string };
  droppedQuote?: boolean;
  verdict: { risk: boolean; head: string; body: string; basis: string };
};

const SCENARIOS: Record<ScenarioId, Scenario> = {
  liability: {
    label: "4.2 Liability",
    no: "4.2",
    title: "Liability",
    text: "The Supplier shall not be liable for any loss arising from delays of any duration.",
    policyScores: [0.94, 0.86, 0.52, 0.47, 0.41, 0.38, 0.33, 0.3, 0.27, 0.24, 0.2, 0.16],
    lawScores: [0.88, 0.71, 0.49, 0.44, 0.36, 0.31, 0.25, 0.21, 0.18],
    policies: ["Liability must be capped", "Delays carry a penalty"],
    laws: ["Liability for late performance", "Penalty clauses"],
    articles: [
      { name: "Liability for late performance", status: "force" },
      { name: "Penalty clauses", status: "force" },
    ],
    verdict: {
      risk: true,
      head: "Clause 4.2 removes all liability for delay",
      body: "Your policy requires a liability cap and a delay penalty",
      basis: "2 articles, both quotes checked",
    },
  },
  notice: {
    label: "7.1 Termination",
    no: "7.1",
    title: "Termination",
    text: "Either party may terminate this agreement with 15 days' written notice.",
    policyScores: [0.91, 0.58, 0.5, 0.45, 0.4, 0.36, 0.31, 0.28, 0.25, 0.22, 0.19, 0.15],
    lawScores: [0.9, 0.55, 0.46, 0.4, 0.35, 0.3, 0.24, 0.2, 0.17],
    policies: ["Notice of at least 30 days"],
    laws: ["Minimum notice period"],
    articles: [{ name: "Minimum notice period", status: "amended" }],
    rule: { name: "Notice period", clause: 15, limit: 30, unit: "days" },
    verdict: {
      risk: true,
      head: "Notice is 15 days, the legal minimum is 30",
      body: "Found by the number rule before any AI review",
      basis: "1 article, version in force",
    },
  },
  law: {
    label: "9.1 Governing law",
    no: "9.1",
    title: "Governing law",
    text: "This contract is governed by Algerian law and disputes go to the courts of Algiers.",
    policyScores: [0.95, 0.54, 0.49, 0.43, 0.39, 0.34, 0.3, 0.27, 0.23, 0.2, 0.17, 0.14],
    lawScores: [0.84, 0.77, 0.66, 0.42, 0.37, 0.3, 0.26, 0.2, 0.16],
    policies: ["Algerian law and courts"],
    laws: ["Choice of court", "Court jurisdiction", "one former text"],
    articles: [
      { name: "Choice of court", status: "force" },
      { name: "Court jurisdiction", status: "force" },
      { name: "Choice of court, former text", status: "repealed" },
    ],
    droppedQuote: true,
    verdict: {
      risk: false,
      head: "Governing law matches your policy",
      body: "Algerian law and the courts of Algiers, as required",
      basis: "2 articles, 1 citation dropped",
    },
  },
};

const STAGES = ["Read", "Match", "Check the law", "Number rules", "Check quotes", "Decide"];

// fixed diagram canvas, scaled to fit; two rows of three, joined by one line
const W = 1080;
const CARD_W = 328;
const CARD_H = 282;
const GAP_X = (W - CARD_W * 3) / 2;
const GAP_Y = 76;
const H = CARD_H * 2 + GAP_Y;
const col = (i: number) => (i % 3) * (CARD_W + GAP_X);
const row = (i: number) => Math.floor(i / 3) * (CARD_H + GAP_Y);
const MID = 26; // connectors meet the cards at header height

const CONNECTORS = [
  `M ${CARD_W} ${MID} L ${CARD_W + GAP_X} ${MID}`,
  `M ${CARD_W * 2 + GAP_X} ${MID} L ${W - CARD_W} ${MID}`,
  `M ${W - CARD_W / 2} ${CARD_H} L ${W - CARD_W / 2} ${CARD_H + GAP_Y / 2} L ${CARD_W / 2} ${CARD_H + GAP_Y / 2} L ${CARD_W / 2} ${CARD_H + GAP_Y}`,
  `M ${CARD_W} ${row(3) + MID} L ${CARD_W + GAP_X} ${row(3) + MID}`,
  `M ${CARD_W * 2 + GAP_X} ${row(3) + MID} L ${W - CARD_W} ${row(3) + MID}`,
];

const THRESHOLD = 0.6;

function stateOf(i: number, active: number, outage: boolean): State {
  if (outage && i >= 2) {
    if (i === 2) return active > 2 ? "failed" : active === 2 ? "running" : "waiting";
    if (i < 5) return active >= i ? "skipped" : "waiting";
    return active > 5 ? "failed" : active === 5 ? "running" : "waiting";
  }
  return i < active ? "done" : i === active ? "running" : "waiting";
}

/* ---------- small pieces ---------- */

function Appear({ delay = 0, children, className }: { delay?: number; children: ReactNode; className?: string }) {
  return (
    <motion.div
      className={className}
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.45, delay, ease: EASE }}
    >
      {children}
    </motion.div>
  );
}

function StatusChip({ state }: { state: State }) {
  const map: Record<State, { text: string; cls: string; icon?: ReactNode }> = {
    waiting: { text: "", cls: "" },
    running: { text: "Running", cls: "text-[#ca3500]" },
    done: { text: "Done", cls: "text-[#5b5f6b]", icon: <CheckIcon size={12} weight="bold" /> },
    failed: { text: "Failed", cls: "text-[#b2432c]", icon: <WarningIcon size={12} weight="bold" /> },
    skipped: { text: "Not run", cls: "text-[#9a9da6]", icon: <MinusIcon size={12} weight="bold" /> },
  };
  const s = map[state];
  return (
    <span className={`flex items-center gap-1 text-[11.5px] font-medium ${s.cls}`}>
      {s.icon}
      {s.text}
    </span>
  );
}

function Lines({ n, rtl, hl }: { n: number; rtl?: boolean; hl?: { line: number; from: number; to: number } }) {
  const widths = [96, 88, 92, 64, 84, 72];
  return (
    <div className="space-y-[7px]" dir={rtl ? "rtl" : undefined}>
      {Array.from({ length: n }, (_, i) => (
        <div key={i} className="relative h-[5px] rounded-full bg-[#e6e9ef]" style={{ width: `${widths[i % widths.length]}%` }}>
          {hl && hl.line === i ? (
            <motion.span
              className="absolute inset-y-[-3px] rounded-[2px] bg-[#ffe6b8] ring-1 ring-[#f0a020]/60"
              style={rtl ? { right: `${hl.from}%` } : { left: `${hl.from}%` }}
              initial={{ width: 0 }}
              animate={{ width: `${hl.to - hl.from}%` }}
              transition={{ duration: 0.9, delay: rtl ? 0.9 : 0.3, ease: EASE }}
            />
          ) : null}
        </div>
      ))}
    </div>
  );
}

function Bars({ scores, label, kept }: { scores: number[]; label: string; kept: string[] }) {
  const n = scores.filter((s) => s >= THRESHOLD).length;
  return (
    <div>
      <div className="flex items-baseline justify-between text-[11.5px]">
        <span className="text-[#5b5f6b]">{label}</span>
        <span className="text-[#7a7d86] tabular-nums">
          {scores.length} found, <span className="text-[#1d1f26]">{n} kept</span>
        </span>
      </div>
      <div className="relative mt-2 flex h-9 items-end gap-[3px]">
        <div className="absolute inset-x-0 border-t border-dashed border-[#c9cdd6]" style={{ bottom: `${THRESHOLD * 100}%` }} />
        {scores.map((s, i) => (
          <motion.span
            key={i}
            className="flex-1 origin-bottom rounded-[1.5px]"
            style={{ height: `${s * 100}%` }}
            initial={{ scaleY: 0, backgroundColor: "#d5d9e2" }}
            animate={{
              scaleY: 1,
              backgroundColor: s >= THRESHOLD ? "#ff9500" : "#e3e6ee",
            }}
            transition={{
              scaleY: { duration: 0.5, delay: 0.05 * i, ease: EASE },
              backgroundColor: { duration: 0.4, delay: 0.9 },
            }}
          />
        ))}
      </div>
      <Appear delay={1.2} className="mt-1.5 truncate text-[11.5px] text-[#45474f]">
        {kept.join(", ")}
      </Appear>
    </div>
  );
}

/* ---------- stage bodies ---------- */

function Body({ i, sc, outage }: { i: number; sc: Scenario; outage: boolean }) {
  if (outage && (i === 3 || i === 4)) {
    return (
      <div className="flex h-full flex-col items-start justify-center gap-1.5">
        <p className="text-[13px] text-[#5b5f6b]">Not run</p>
        <p className="text-[12px] leading-relaxed text-[#9a9da6]">This step needs the law database</p>
      </div>
    );
  }

  switch (i) {
    case 0:
      return (
        <div className="flex h-full flex-col">
          <Appear className="flex items-center gap-2 text-[12px] text-[#45474f]">
            <FileTextIcon size={14} className="text-[#7a7d86]" />
            Supply_agreement_Atlas_v3.pdf
          </Appear>
          <div className="mt-3 space-y-[5px] rounded-md border border-[#e6e9ef] bg-[#f7f9fc] p-2.5">
            {["1", "2", "3", sc.no, "8"].map((n, k) => {
              const hit = n === sc.no;
              return (
                <motion.div
                  key={k}
                  className={`flex items-center gap-2 rounded-[3px] px-1.5 py-[3px] ${hit ? "bg-[#fff4e0] ring-1 ring-[#f0a020]/70" : ""}`}
                  initial={{ opacity: 0, x: -8 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ duration: 0.35, delay: 0.25 + k * 0.12, ease: EASE }}
                >
                  <span className={`w-6 text-[10.5px] tabular-nums ${hit ? "text-[#ca3500]" : "text-[#9a9da6]"}`}>{n}</span>
                  {hit ? (
                    <span className="text-[11.5px] font-medium text-[#1d1f26]">{sc.title}</span>
                  ) : (
                    <span className="h-[4px] flex-1 rounded-full bg-[#e6e9ef]" style={{ maxWidth: `${55 + ((k * 17) % 35)}%` }} />
                  )}
                </motion.div>
              );
            })}
          </div>
          <Appear delay={1.2} className="mt-auto flex gap-4 pt-2 text-[11.5px] text-[#7a7d86] tabular-nums">
            <span>9 pages</span>
            <span>23 clauses</span>
            <span>Scans go through OCR first</span>
          </Appear>
        </div>
      );

    case 1:
      return (
        <div className="space-y-4">
          <Bars scores={sc.policyScores} label="Your policies" kept={sc.policies} />
          <Bars scores={sc.lawScores} label="Algerian law" kept={sc.laws} />
        </div>
      );

    case 2:
      if (outage) {
        return (
          <Appear className="flex h-full flex-col justify-center">
            <div className="flex items-center gap-2 text-[13px] font-medium text-[#b2432c]">
              <WarningIcon size={16} weight="bold" />
              Law database unreachable
            </div>
            <p className="mt-2 text-[12px] leading-relaxed text-[#5b5f6b]">
              The check stops here. No article is assumed to be in force without the database confirming it.
            </p>
          </Appear>
        );
      }
      return (
        <div className="space-y-2.5">
          {sc.articles.map((a, k) => (
            <Appear key={a.name} delay={0.2 + k * 0.35} className="rounded-md border border-[#e6e9ef] bg-[#f7f9fc] px-3 py-2.5">
              <div className="flex items-center justify-between gap-3">
                <span className={`truncate text-[12.5px] ${a.status === "repealed" ? "text-[#9a9da6] line-through" : "text-[#1d1f26]"}`}>
                  {a.name}
                </span>
                {a.status === "force" ? (
                  <span className="shrink-0 text-[11px] text-[#2f8a5f]">In force</span>
                ) : a.status === "repealed" ? (
                  <span className="shrink-0 text-[11px] text-[#b2432c]">Repealed</span>
                ) : (
                  <span className="shrink-0 text-[11px] text-[#ca3500]">Amended</span>
                )}
              </div>
              {a.status === "amended" ? (
                <motion.p
                  className="mt-1.5 text-[11.5px] text-[#5b5f6b]"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  transition={{ delay: 1, duration: 0.4 }}
                >
                  <span className="line-through">Original text</span> replaced by the version in force
                </motion.p>
              ) : null}
              {a.status === "repealed" ? (
                <motion.p
                  className="mt-1.5 text-[11.5px] text-[#7a7d86]"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  transition={{ delay: 1, duration: 0.4 }}
                >
                  Dropped, it no longer applies
                </motion.p>
              ) : null}
            </Appear>
          ))}
        </div>
      );

    case 3:
      if (!sc.rule) {
        return (
          <Appear className="flex h-full flex-col justify-center">
            <p className="text-[13px] text-[#45474f]">No number limits apply to this clause</p>
            <p className="mt-2 text-[12px] leading-relaxed text-[#7a7d86]">
              Durations, amounts and deadlines are compared exactly with the law, before any AI review
            </p>
          </Appear>
        );
      }
      return (
        <div className="flex h-full flex-col">
          <p className="text-[12px] text-[#5b5f6b]">{sc.rule.name}</p>
          {[
            { k: "In the clause", v: sc.rule.clause, c: "#c2553f" },
            { k: "Legal minimum", v: sc.rule.limit, c: "#9a9da6" },
          ].map((r, n) => (
            <div key={r.k} className="mt-3">
              <div className="flex justify-between text-[11.5px]">
                <span className="text-[#7a7d86]">{r.k}</span>
                <span className="text-[#1d1f26] tabular-nums">
                  {r.v} {sc.rule!.unit}
                </span>
              </div>
              <div className="mt-1.5 h-1.5 rounded-full bg-[#eceef2]">
                <motion.div
                  className="h-full origin-left rounded-full"
                  style={{ width: `${(r.v / 40) * 100}%`, backgroundColor: r.c }}
                  initial={{ scaleX: 0 }}
                  animate={{ scaleX: 1 }}
                  transition={{ duration: 0.8, delay: 0.2 + n * 0.3, ease: EASE }}
                />
              </div>
            </div>
          ))}
          <Appear delay={1.3} className="mt-auto flex items-center gap-2 pt-3 text-[12px] font-medium text-[#b2432c]">
            <WarningIcon size={14} weight="bold" />
            Below the legal minimum
          </Appear>
        </div>
      );

    case 4:
      return (
        <div className="flex h-full flex-col">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <p className="mb-2 text-[11px] text-[#7a7d86]">Official text, French</p>
              <Lines n={4} hl={{ line: 1, from: 18, to: 78 }} />
            </div>
            <div>
              <p className="mb-2 text-right text-[11px] text-[#7a7d86]">Official text, Arabic</p>
              <Lines n={4} rtl hl={{ line: 1, from: 10, to: 70 }} />
            </div>
          </div>
          <Appear delay={1.8} className="mt-4 flex items-center gap-2 text-[12px] text-[#2f8a5f]">
            <CheckIcon size={14} weight="bold" />
            Quote matches the official text, word for word
          </Appear>
          {sc.droppedQuote ? (
            <Appear delay={2.1} className="mt-2 flex items-start gap-2 text-[12px] leading-snug text-[#b2432c]">
              <WarningIcon size={14} weight="bold" className="mt-px shrink-0" />
              1 citation dropped, its quote is not in the official text
            </Appear>
          ) : null}
        </div>
      );

    default: {
      if (outage) {
        return (
          <Appear className="flex h-full flex-col rounded-md border border-[#f1cfc5] bg-[#fdf4f1] p-3.5">
            <span className="flex items-center gap-1.5 text-[11.5px] font-medium text-[#b2432c]">
              <WarningIcon size={13} weight="bold" />
              Check failed
            </span>
            <p className="mt-2 text-[13.5px] leading-snug font-medium text-[#1d1f26]">Not approved</p>
            <p className="mt-1.5 text-[12px] leading-relaxed text-[#5b5f6b]">The law could not be checked. Run it again once the database is back</p>
            <p className="mt-auto flex items-center gap-1.5 border-t border-[#e6e9ef] pt-2.5 text-[11.5px] text-[#5b5f6b]">
              <LockSimpleIcon size={13} className="shrink-0" />
              Never a pass that was not verified
            </p>
          </Appear>
        );
      }
      const v = sc.verdict;
      return (
        <Appear
          className={`flex h-full flex-col rounded-md border p-3.5 ${
            v.risk ? "border-[#f1cfc5] bg-[#fdf4f1]" : "border-[#cfe6d9] bg-[#f3f9f5]"
          }`}
        >
          <span className={`flex items-center gap-1.5 text-[11.5px] font-medium ${v.risk ? "text-[#b2432c]" : "text-[#2f8a5f]"}`}>
            {v.risk ? <WarningIcon size={13} weight="bold" /> : <CheckIcon size={13} weight="bold" />}
            {v.risk ? "High risk" : "Compliant"}
          </span>
          <p className="mt-2 text-[13.5px] leading-snug font-medium text-[#1d1f26]">{v.head}</p>
          <p className="mt-1.5 text-[12px] leading-relaxed text-[#5b5f6b]">{v.body}</p>
          <div className="mt-auto border-t border-[#e6e9ef] pt-2.5 text-[11.5px] text-[#7a7d86]">Legal basis: {v.basis}</div>
          <p className={`mt-1.5 flex items-center gap-1.5 text-[11.5px] ${v.risk ? "text-[#5b5f6b]" : "text-[#2f8a5f]"}`}>
            {v.risk ? <LockSimpleIcon size={13} /> : <CheckIcon size={13} weight="bold" />}
            {v.risk ? "Approval blocked until resolved" : "Ready for approval"}
          </p>
        </Appear>
      );
    }
  }
}

/* ---------- card ---------- */

function StageCard({
  i,
  state,
  sc,
  outage,
  runKey,
  onSelect,
  progressMs,
}: {
  i: number;
  state: State;
  sc: Scenario;
  outage: boolean;
  runKey: string;
  onSelect: () => void;
  progressMs: number;
}) {
  const reached = state !== "waiting";
  const failed = state === "failed";
  return (
    <div
      className={`relative flex h-full flex-col overflow-hidden rounded-[14px] border bg-white transition-[border-color,box-shadow] duration-300 ${
        state === "running"
          ? "border-[#ff9500]/70 shadow-[0_0_0_4px_rgba(255,149,0,.12),0_10px_24px_-14px_rgba(31,41,72,.35)]"
          : failed
            ? "border-[#c2553f]/45"
            : "border-[#e1e4ea]"
      }`}
    >
      <button
        type="button"
        onClick={onSelect}
        className="flex h-[52px] shrink-0 items-center gap-3 border-b border-[#eceef2] px-4 text-left transition-colors hover:bg-[#f7f9fc] focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-[#ff9500]"
        aria-label={`Show step ${i + 1}, ${STAGES[i]}`}
      >
        <span
          className={`flex size-6 shrink-0 items-center justify-center rounded-[5px] text-[11.5px] font-semibold tabular-nums transition-colors duration-300 ${
            failed
              ? "bg-[#c2553f] text-white"
              : reached && state !== "skipped"
                ? "bg-[#ff9500] text-white"
                : "border border-[#d5d9e2] text-[#7a7d86]"
          }`}
        >
          {i + 1}
        </span>
        <span className={`text-[14px] font-medium transition-colors ${reached ? "text-[#1d1f26]" : "text-[#9a9da6]"}`}>{STAGES[i]}</span>
        <span className="ml-auto">
          <StatusChip state={state} />
        </span>
      </button>

      <div className="relative min-h-0 flex-1 p-4">
        {reached ? (
          <div key={runKey} className="h-full">
            <Body i={i} sc={sc} outage={outage} />
          </div>
        ) : (
          <div className="space-y-2.5 pt-1 opacity-60">
            <div className="h-[5px] w-2/3 rounded-full bg-[#eceef2]" />
            <div className="h-[5px] w-1/2 rounded-full bg-[#eceef2]" />
            <div className="h-[5px] w-3/5 rounded-full bg-[#eceef2]" />
          </div>
        )}
      </div>

      {state === "running" && progressMs > 0 ? (
        <motion.div
          key={`p-${runKey}`}
          className="absolute inset-x-0 bottom-0 h-0.5 origin-left bg-[#ff9500]"
          initial={{ scaleX: 0 }}
          animate={{ scaleX: 1 }}
          transition={{ duration: progressMs / 1000, ease: "linear" }}
        />
      ) : null}
    </div>
  );
}

/* ---------- controls ---------- */

function Controls({
  scenario,
  setScenario,
  outage,
  setOutage,
}: {
  scenario: ScenarioId;
  setScenario: (s: ScenarioId) => void;
  outage: boolean;
  setOutage: (v: boolean) => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
      <div className="flex w-full flex-wrap items-center gap-3 sm:w-auto">
        <span className="text-[12.5px] text-[#7a7d86]">Example clause</span>
        <div role="group" aria-label="Example clause" className="grid w-full grid-cols-3 rounded-[10px] border border-[#d6dae3] p-0.5 sm:flex sm:w-auto">
          {(Object.keys(SCENARIOS) as ScenarioId[]).map((id) => {
            const on = id === scenario;
            return (
              <button
                key={id}
                type="button"
                aria-pressed={on}
                onClick={() => setScenario(id)}
                className={`truncate rounded-[8px] px-2 py-1.5 text-[12px] font-medium whitespace-nowrap sm:px-3 sm:text-[12.5px] transition-colors focus-visible:outline-2 focus-visible:outline-[#ff9500] ${
                  on ? "bg-[#15171c] text-white" : "text-[#5b5f6b] hover:text-[#1d1f26]"
                }`}
              >
                <span className="sm:hidden">{SCENARIOS[id].title}</span>
                <span className="hidden sm:inline">{SCENARIOS[id].label}</span>
              </button>
            );
          })}
        </div>
      </div>

      <div className="flex items-center gap-3 sm:ml-auto">
        <button
          type="button"
          role="switch"
          aria-checked={outage}
          onClick={() => setOutage(!outage)}
          className="flex items-center gap-2.5 rounded-[9px] py-1 pr-1 text-[12.5px] text-[#5b5f6b] transition-colors hover:text-[#1d1f26] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#ff9500]"
        >
          Law database offline
          <span className={`relative h-5 w-9 rounded-full transition-colors duration-200 ${outage ? "bg-[#c2553f]" : "bg-[#d5d9e2]"}`}>
            <span
              className={`absolute top-0.5 left-0.5 size-4 rounded-full bg-white transition-transform duration-200 ${outage ? "translate-x-4" : ""}`}
            />
          </span>
        </button>
      </div>
    </div>
  );
}

/* ---------- section ---------- */

function HowItWorks() {
  const reduce = useReducedMotion() ?? false;
  const panel = useRef<HTMLDivElement>(null);
  const frame = useRef<HTMLDivElement>(null);
  const inView = useInView(panel, { amount: 0.35 });

  const [scenario, setScenarioRaw] = useState<ScenarioId>("liability");
  const [outage, setOutageRaw] = useState(false);
  const [active, setActive] = useState(reduce ? 6 : 0);
  const [run, setRun] = useState(0);
  const [started, setStarted] = useState(false);
  const [width, setWidth] = useState(W);

  const sc = SCENARIOS[scenario];
  const restart = () => {
    setRun((r) => r + 1);
    setActive(reduce ? 6 : 0);
  };
  const setScenario = (s: ScenarioId) => {
    setScenarioRaw(s);
    restart();
  };
  const setOutage = (v: boolean) => {
    setOutageRaw(v);
    restart();
  };

  // the first time the panel scrolls into view, play from the start
  useEffect(() => {
    if (inView && !started) {
      setStarted(true);
      setRun((r) => r + 1);
      setActive(reduce ? 6 : 0);
    }
  }, [inView, started, reduce]);

  const skipping = outage && (active === 3 || active === 4);
  const stepMs = active >= 6 ? HOLD_MS : skipping ? SKIP_MS : STEP_MS;

  useEffect(() => {
    if (reduce || !inView || !started) return;
    const t = window.setTimeout(() => {
      if (active >= 6) {
        setRun((r) => r + 1);
        setActive(0);
      } else setActive((a) => a + 1);
    }, stepMs);
    return () => window.clearTimeout(t);
  }, [active, inView, started, reduce, stepMs, run]);

  useLayoutEffect(() => {
    const el = frame.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setWidth(e.contentRect.width));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const diagram = width >= 860;
  const scale = Math.min(1, width / W);
  const runKey = `${scenario}-${outage}-${run}`;
  const states = STAGES.map((_, i) => stateOf(i, active, outage));
  // after a failed law check the line stops: nothing flows on from it
  const connectorOn = (k: number) => states[k + 1] !== "waiting" && !(outage && k >= 2);

  const cards = STAGES.map((_, i) => (
    <StageCard
      key={i}
      i={i}
      state={states[i]}
      sc={sc}
      outage={outage}
      runKey={runKey}
      progressMs={reduce ? 0 : stepMs}
      onSelect={() => setActive(i)}
    />
  ));

  return (
    <section id="how-it-works" className="w-full scroll-mt-24 px-4 py-20 md:py-28">
      <motion.div
        initial="hidden"
        whileInView="visible"
        viewport={viewport}
        variants={fadeUp}
        className="mx-auto mb-12 max-w-3xl space-y-4 text-center"
      >
        <h2 className="text-3xl font-semibold tracking-[-0.02em] text-balance md:text-[44px] md:leading-tight">How it works</h2>
        <p className="text-base text-[#5b5f6b] text-pretty md:text-[17px]">
          Follow one clause from upload to a decision, through every check Derham runs
        </p>
      </motion.div>

      <div
        ref={panel}
        className="mx-auto max-w-[1176px] overflow-hidden rounded-xl border border-[#d6dae3] bg-white shadow-[0_1px_2px_rgba(16,18,28,.05),0_28px_60px_-28px_rgba(31,41,72,.38)]"
      >
        <div className="p-4 md:px-6 md:pt-5 md:pb-5">
        <Controls
          scenario={scenario}
          setScenario={setScenario}
          outage={outage}
          setOutage={setOutage}
        />

        <div className="mt-4 rounded-lg border border-[#e6e9ef] bg-[#fbfbfa] px-4 py-3">
          <AnimatePresence mode="wait" initial={false}>
            <motion.p
              key={scenario}
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.2 }}
              className="font-serif text-[14.5px] leading-relaxed text-[#1d1f26]"
            >
              <span className="font-semibold text-[#ca3500]">
                {sc.no} {sc.title}.
              </span>{" "}
              {sc.text}
            </motion.p>
          </AnimatePresence>
        </div>
        </div>

        <div ref={frame} className="border-t border-[#e6e9ef] bg-[#f4f6f9] p-4 md:p-6">
          {diagram ? (
            <div className="mx-auto" style={{ height: H * scale, width: W * scale }}>
              <div className="relative origin-top-left" style={{ width: W, height: H, transform: `scale(${scale})` }}>
                <svg aria-hidden width={W} height={H} className="absolute inset-0 overflow-visible">
                  {CONNECTORS.map((d, k) => (
                    <g key={k}>
                      <path d={d} fill="none" stroke="#d6dae3" strokeWidth={1.5} />
                      <motion.path
                        d={d}
                        fill="none"
                        stroke="#ff9500"
                        strokeWidth={1.5}
                        initial={false}
                        animate={{ pathLength: connectorOn(k) ? 1 : 0, opacity: connectorOn(k) ? 1 : 0 }}
                        transition={{ duration: reduce ? 0 : k === 2 ? 0.9 : 0.5, ease: EASE }}
                      />
                    </g>
                  ))}
                </svg>
                {CONNECTORS.map((d, k) =>
                  connectorOn(k) && active === k + 1 && !reduce ? (
                    <motion.span
                      key={`dot-${k}-${runKey}`}
                      aria-hidden
                      className="absolute top-0 left-0 size-2 rounded-[2px] bg-[#ff9500]"
                      style={{ offsetPath: `path("${d}")`, offsetRotate: "0deg" }}
                      initial={{ offsetDistance: "0%", opacity: 0 }}
                      animate={{ offsetDistance: "100%", opacity: [0, 1, 1, 0] }}
                      transition={{ duration: k === 2 ? 0.9 : 0.5, ease: EASE }}
                    />
                  ) : null,
                )}
                {cards.map((c, i) => (
                  <div key={i} className="absolute" style={{ left: col(i), top: row(i), width: CARD_W, height: CARD_H }}>
                    {c}
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="space-y-3">
              {cards.map((c, i) => (
                <div key={i} className="min-h-[220px] [&>div]:min-h-[220px]">
                  {c}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
      <p className="mt-4 text-center text-xs text-[#7a7d86]">Example clauses and articles, for illustration</p>
    </section>
  );
}

export default HowItWorks;

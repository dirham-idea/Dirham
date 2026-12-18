import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { animate, motion, useReducedMotion } from "motion/react";
import { format, parseISO } from "date-fns";
import { cn } from "@/lib/utils";
import {
  ACTIVITY_PERIODS,
  type ActivityDay,
  type ActivityMetricKey,
  type ActivityPeriod,
} from "@/lib/contract-analytics";

// Adapted from 21st.dev's "KPI Stat Card" (selectable metric tiles over one
// chart, pointer and keyboard crosshair). Counts per day are small whole
// numbers, so they are drawn as bars, not a smoothed line that would invent
// values between days. 90 days are grouped by week to stay readable.

const METRICS: { key: ActivityMetricKey; label: string; unit: [string, string] }[] = [
  { key: "added", label: "Contracts added", unit: ["contract added", "contracts added"] },
  { key: "checked", label: "Checks completed", unit: ["check completed", "checks completed"] },
  { key: "findings", label: "Findings raised", unit: ["finding raised", "findings raised"] },
];

interface Bucket {
  start: string;
  end: string;
  value: number;
}

function bucketize(days: ActivityDay[], period: ActivityPeriod, key: ActivityMetricKey): Bucket[] {
  const slice = days.slice(-period);
  const size = period === 90 ? 7 : 1;
  const out: Bucket[] = [];
  // Group from the most recent day backwards, so the last bar is "this week".
  for (let end = slice.length; end > 0; end -= size) {
    const part = slice.slice(Math.max(0, end - size), end);
    out.unshift({
      start: part[0].day,
      end: part[part.length - 1].day,
      value: part.reduce((n, d) => n + d[key], 0),
    });
  }
  return out;
}

function bucketLabel(b: Bucket): string {
  const s = parseISO(b.start);
  if (b.start === b.end) return format(s, "EEE d MMM");
  return `${format(s, "d MMM")} to ${format(parseISO(b.end), "d MMM")}`;
}

function useCountUp(value: number) {
  const reduce = useReducedMotion();
  const [display, setDisplay] = useState(value);
  const current = useRef(value);
  useEffect(() => {
    if (reduce) {
      current.current = value;
      setDisplay(value);
      return;
    }
    const controls = animate(current.current, value, {
      duration: 0.6,
      ease: [0.16, 1, 0.3, 1],
      onUpdate: (v) => {
        current.current = v;
        setDisplay(Math.round(v));
      },
    });
    return () => controls.stop();
  }, [value, reduce]);
  return display;
}

function Figure({ value }: { value: number }) {
  return <>{useCountUp(value).toLocaleString("en-GB")}</>;
}

const W = 600;
const H = 160;
const GAP = 0.28; // share of each slot left empty between bars

const segmented =
  "rounded-md px-2.5 py-1 text-xs font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-orange-700";

export function ActivityChart({ days }: { days: ActivityDay[] }) {
  const uid = useId();
  const reduce = useReducedMotion();
  const [period, setPeriod] = useState<ActivityPeriod>(30);
  const [metricKey, setMetricKey] = useState<ActivityMetricKey>("added");
  const [hover, setHover] = useState<number | null>(null);
  const chartRef = useRef<HTMLDivElement>(null);

  const metric = METRICS.find((m) => m.key === metricKey)!;
  const buckets = useMemo(() => bucketize(days, period, metricKey), [days, period, metricKey]);
  const totals = useMemo(
    () =>
      Object.fromEntries(
        METRICS.map((m) => [m.key, days.slice(-period).reduce((n, d) => n + d[m.key], 0)]),
      ) as Record<ActivityMetricKey, number>,
    [days, period],
  );
  const max = Math.max(1, ...buckets.map((b) => b.value));
  const slot = W / buckets.length;
  const barW = slot * (1 - GAP);
  // Whole-number gridlines: 0, half and top, rounded so labels are integers.
  const top = max <= 4 ? max : Math.ceil(max / 2) * 2;
  const ticks = top <= 1 ? [0, top] : [0, top / 2, top];

  useEffect(() => setHover(null), [period, metricKey]);

  const onPointer = (e: PointerEvent<HTMLDivElement>) => {
    const rect = chartRef.current?.getBoundingClientRect();
    if (!rect) return;
    const ratio = Math.min(Math.max((e.clientX - rect.left) / rect.width, 0), 0.9999);
    setHover(Math.floor(ratio * buckets.length));
  };

  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    const last = buckets.length - 1;
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      e.preventDefault();
      const dir = e.key === "ArrowRight" ? 1 : -1;
      setHover((h) => Math.min(Math.max((h ?? (dir > 0 ? -1 : last + 1)) + dir, 0), last));
    } else if (e.key === "Home") {
      e.preventDefault();
      setHover(0);
    } else if (e.key === "End") {
      e.preventDefault();
      setHover(last);
    } else if (e.key === "Escape") {
      setHover(null);
    }
  };

  const hovered = hover !== null ? buckets[hover] : null;
  const unit = (n: number) => `${n} ${metric.unit[n === 1 ? 0 : 1]}`;
  const empty = totals[metricKey] === 0;

  return (
    <section aria-labelledby={`${uid}-title`} className="p-6 border rounded-xl shadow-island bg-card">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id={`${uid}-title`} className="text-lg font-semibold font-title">
            Activity
          </h2>
          <p className="text-sm text-muted-foreground">
            Last {period} days{period === 90 ? ", by week" : ", by day"}
          </p>
        </div>
        <div role="group" aria-label="Period" className="flex rounded-lg border bg-muted/60 p-0.5">
          {ACTIVITY_PERIODS.map((p) => (
            <button
              key={p}
              type="button"
              aria-pressed={p === period}
              onClick={() => setPeriod(p)}
              className={cn(
                segmented,
                p === period ? "bg-card text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground",
              )}
            >
              {p} days
            </button>
          ))}
        </div>
      </div>

      <div role="group" aria-label="Measure" className="mt-5 grid grid-cols-3 gap-2">
        {METRICS.map((m) => {
          const active = m.key === metricKey;
          return (
            <button
              key={m.key}
              type="button"
              aria-pressed={active}
              onClick={() => setMetricKey(m.key)}
              className={cn(
                "rounded-lg border px-3 py-2.5 text-start transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-orange-700",
                active ? "border-primary/60 bg-primary/5" : "hover:bg-muted/50",
              )}
            >
              <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
                <span
                  aria-hidden
                  className={cn("size-2 rounded-full", active ? "bg-primary" : "bg-muted-foreground/30")}
                />
                {m.label}
              </span>
              <span className="mt-1 block text-2xl font-title font-semibold tabular-nums">
                <Figure value={totals[m.key]} />
              </span>
            </button>
          );
        })}
      </div>

      <div className="mt-5">
        {/* Announces the bar under the keyboard or pointer. */}
        <p aria-live="polite" className="h-5 text-sm tabular-nums">
          {hovered ? (
            <>
              <span className="font-medium">{unit(hovered.value)}</span>
              <span className="text-muted-foreground">, {bucketLabel(hovered)}</span>
            </>
          ) : (
            <span className="text-muted-foreground">
              {empty ? `No ${metric.unit[1]} in this period.` : "Point at a bar, or focus the chart and use the arrow keys."}
            </span>
          )}
        </p>

        <div className="mt-2 grid grid-cols-[auto_1fr] gap-x-2">
          <div aria-hidden className="relative h-40 w-6 text-[11px] text-muted-foreground tabular-nums">
            {ticks.map((t) => (
              <span key={t} className="absolute end-0 -translate-y-1/2" style={{ top: `${(1 - t / top) * 100}%` }}>
                {t}
              </span>
            ))}
          </div>
          <div
            ref={chartRef}
            role="group"
            tabIndex={0}
            aria-label={`${metric.label}, last ${period} days: ${totals[metricKey]} in total. Use the arrow keys to read each ${period === 90 ? "week" : "day"}.`}
            onPointerMove={onPointer}
            onPointerLeave={() => setHover(null)}
            onKeyDown={onKey}
            onBlur={() => setHover(null)}
            className="relative h-40 rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-orange-700 focus-visible:ring-offset-2"
          >
            <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="size-full overflow-visible" aria-hidden>
              {ticks.map((t) => (
                <line
                  key={t}
                  x1={0}
                  x2={W}
                  y1={(1 - t / top) * H}
                  y2={(1 - t / top) * H}
                  className="stroke-border"
                  strokeWidth={1}
                  vectorEffect="non-scaling-stroke"
                />
              ))}
              {buckets.map((b, i) => {
                const h = (b.value / top) * H;
                const isHover = hover === i;
                return (
                  <g key={`${period}-${metricKey}-${b.start}`}>
                    {isHover && (
                      <rect x={i * slot} y={0} width={slot} height={H} className="fill-muted" />
                    )}
                    <motion.rect
                      x={i * slot + (slot - barW) / 2}
                      width={barW}
                      rx={Math.min(3, barW / 2)}
                      initial={reduce ? false : { y: H, height: 0 }}
                      animate={{ y: H - h, height: h }}
                      transition={{ duration: reduce ? 0 : 0.45, ease: [0.16, 1, 0.3, 1], delay: reduce ? 0 : i * 0.008 }}
                      className={cn(isHover ? "fill-orange-700" : "fill-primary")}
                    />
                  </g>
                );
              })}
            </svg>
          </div>
          <div />
          <div aria-hidden className="mt-1.5 flex justify-between text-[11px] text-muted-foreground tabular-nums">
            <span>{format(parseISO(buckets[0].start), "d MMM")}</span>
            <span>Today</span>
          </div>
        </div>

        <table className="sr-only">
          <caption>
            {metric.label}, last {period} days
          </caption>
          <thead>
            <tr>
              <th scope="col">{period === 90 ? "Week" : "Day"}</th>
              <th scope="col">{metric.label}</th>
            </tr>
          </thead>
          <tbody>
            {buckets.map((b) => (
              <tr key={b.start}>
                <th scope="row">{bucketLabel(b)}</th>
                <td>{b.value}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

import { motion, useInView, useReducedMotion, type Transition } from "motion/react";
import { useRef } from "react";

type VerticalCutRevealProps = {
  children: string;
  splitBy?: "words" | "characters";
  staggerDuration?: number;
  staggerFrom?: "first" | "last" | "center";
  /** Rise from above instead of below. */
  reverse?: boolean;
  transition?: Transition;
  className?: string;
};

/** Text that rises into place piece by piece, each piece cut by its own line box. */
export function VerticalCutReveal({
  children,
  splitBy = "words",
  staggerDuration = 0.08,
  staggerFrom = "first",
  reverse = false,
  transition = { type: "spring", stiffness: 220, damping: 30 },
  className,
}: VerticalCutRevealProps) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true, amount: 0.5 });
  const reduce = useReducedMotion();
  const pieces = splitBy === "words" ? children.split(" ") : [...children];
  const n = pieces.length;
  const order = (i: number) =>
    staggerFrom === "last" ? n - 1 - i : staggerFrom === "center" ? Math.abs(i - (n - 1) / 2) : i;
  const base = (transition as { delay?: number }).delay ?? 0;

  return (
    <span ref={ref} className={className}>
      <span className="sr-only">{children}</span>
      <span aria-hidden>
        {pieces.map((p, i) => (
          <span key={i} className="inline-flex overflow-hidden pb-[0.12em] align-bottom">
            <motion.span
              className="inline-block"
              initial={reduce ? false : { y: reverse ? "-110%" : "110%" }}
              animate={inView || reduce ? { y: 0 } : undefined}
              transition={{ ...transition, delay: base + order(i) * staggerDuration }}
            >
              {p}
            </motion.span>
            {splitBy === "words" && i < n - 1 ? <span>&nbsp;</span> : null}
          </span>
        ))}
      </span>
    </span>
  );
}

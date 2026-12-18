import { motion, useInView, useReducedMotion, type Variants } from "motion/react";
import type { ComponentPropsWithoutRef, ElementType, ReactNode, RefObject } from "react";

// one motion component per tag, created once so re-renders never remount
const cache = new Map<ElementType, ElementType>();
function motionFor(tag: ElementType): ElementType {
  let c = cache.get(tag);
  if (!c) {
    c = motion.create(tag as string) as ElementType;
    cache.set(tag, c);
  }
  return c;
}

const fallback: Variants = {
  hidden: { opacity: 0, y: 16 },
  visible: (i: number) => ({ opacity: 1, y: 0, transition: { delay: i * 0.15, duration: 0.5 } }),
};

type TimelineContentProps<T extends ElementType> = {
  as?: T;
  /** Position in the reveal order; passed to the variants as `custom`. */
  animationNum: number;
  /** The element whose entry into view starts the reveal. */
  timelineRef: RefObject<HTMLElement | null>;
  customVariants?: Variants;
  className?: string;
  children?: ReactNode;
} & Omit<ComponentPropsWithoutRef<T>, "as" | "children" | "className">;

/** Reveals its content in sequence once `timelineRef` scrolls into view. */
export function TimelineContent<T extends ElementType = "div">({
  as,
  animationNum,
  timelineRef,
  customVariants,
  className,
  children,
  ...rest
}: TimelineContentProps<T>) {
  const inView = useInView(timelineRef, { once: true, amount: 0.25 });
  const reduce = useReducedMotion();
  const Comp = motionFor(as ?? "div");
  return (
    <Comp
      {...(rest as Record<string, unknown>)}
      className={className}
      custom={animationNum}
      variants={customVariants ?? fallback}
      initial={reduce ? false : "hidden"}
      animate={inView || reduce ? "visible" : "hidden"}
    >
      {children}
    </Comp>
  );
}

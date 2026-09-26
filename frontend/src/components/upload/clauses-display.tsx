import { useEffect, useRef, useState } from "react";
import { motion } from "motion/react";

interface Clause {
  clause_id?: string;
  text?: string;
  content?: string;
  heading?: string;
  level?: number;
  type?: string;
  confidence?: number;
}

interface ClauseDisplayProps {
  clauses: Clause[];
}

const PIXELS_PER_SECOND = 20;

export default function ClauseDisplay({ clauses }: ClauseDisplayProps) {
  const firstSetRef = useRef<HTMLDivElement>(null);
  const secondSetRef = useRef<HTMLDivElement>(null);
  const [scrollDistance, setScrollDistance] = useState(0);

  useEffect(() => {
    if (firstSetRef.current && secondSetRef.current) {
      // The exact distance from the top of the first copy to the top of the
      // second (duplicate) copy — including whatever gap sits between them —
      // so translating by this amount lands the second copy exactly where
      // the first started, making the loop reset invisible. A hardcoded
      // pixel value here would drift out of sync with the actual content
      // height and either reveal blank space or snap/jump on every loop.
      const delta =
        secondSetRef.current.getBoundingClientRect().top -
        firstSetRef.current.getBoundingClientRect().top;
      setScrollDistance(delta);
    }
  }, [clauses]);

  const renderClauses = (keyPrefix: string) =>
    clauses.map((clause, index) => (
      <div
        key={`${keyPrefix}-${clause.clause_id ?? index}`}
        className="text-left line-clamp-3 text-balance"
      >
        {clause.heading}: {clause.text}
      </div>
    ));

  return (
    <div className="max-w-md text-xs text-muted-foreground max-h-24 mx-auto mask-b-from-80% mask-alpha relative mask-t-from-80% overflow-hidden">
      <motion.div
        className="flex flex-col gap-2"
        animate={scrollDistance > 0 ? { y: [0, -scrollDistance] } : undefined}
        transition={{
          duration: scrollDistance / PIXELS_PER_SECOND,
          repeat: Infinity,
          ease: "linear",
        }}
      >
        <div ref={firstSetRef} className="space-y-2">
          {renderClauses("a")}
        </div>
        <div ref={secondSetRef} className="space-y-2" aria-hidden="true">
          {renderClauses("b")}
        </div>
      </motion.div>
    </div>
  );
}

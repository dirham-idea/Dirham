import { useMemo } from "react";
import type { Highlight } from "@/actions/legal-cases";
import { cn } from "@/lib/utils";
import { KIND_STYLE } from "./kinds";

// The notes as written, with each highlight as a tappable <mark>. Offsets
// come from the backend, which found every quote in this exact text.
export function HighlightedNotes({
  text,
  highlights,
  selected,
  onSelect,
}: {
  text: string;
  highlights: Highlight[];
  selected: number | null;
  onSelect: (index: number | null) => void;
}) {
  const parts = useMemo(() => {
    const out: { text: string; index: number | null }[] = [];
    let at = 0;
    highlights.forEach((h, index) => {
      if (h.start < at || h.end > text.length) return;
      if (h.start > at) out.push({ text: text.slice(at, h.start), index: null });
      out.push({ text: text.slice(h.start, h.end), index });
      at = h.end;
    });
    if (at < text.length) out.push({ text: text.slice(at), index: null });
    return out;
  }, [text, highlights]);

  return (
    <p dir="auto" className="whitespace-pre-wrap text-[15px] leading-7 text-pretty">
      {parts.map((p, i) =>
        p.index === null ? (
          <span key={i}>{p.text}</span>
        ) : (
          <mark
            key={i}
            role="button"
            tabIndex={0}
            aria-pressed={selected === p.index}
            aria-label={`${KIND_STYLE[highlights[p.index].kind].label} : ${p.text}`}
            onClick={() => onSelect(selected === p.index ? null : p.index)}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                onSelect(selected === p.index ? null : p.index);
              }
            }}
            className={cn(
              "rounded-md px-0.5 -mx-0.5 py-0.5 cursor-pointer outline-none box-decoration-clone transition-shadow",
              "focus-visible:ring-[3px] focus-visible:ring-ring/50",
              KIND_STYLE[highlights[p.index].kind].tint,
              selected === p.index && "ring-2 ring-current",
            )}
          >
            {p.text}
          </mark>
        ),
      )}
    </p>
  );
}

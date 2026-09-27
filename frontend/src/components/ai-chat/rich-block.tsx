import { ArrowSquareOutIcon, ClockCounterClockwiseIcon, GlobeIcon } from "@phosphor-icons/react";
import type { RichBlock } from "./types";

export function RichBlockView({ block }: { block: RichBlock }) {
  if (block.type === "search_results") {
    if (block.results.length === 0) return null;
    return (
      <div className="mt-3 space-y-2">
        {block.results.map((result, index) => (
          <a
            key={index}
            href={result.url}
            target="_blank"
            rel="noreferrer"
            className="block p-3 rounded-lg border bg-background hover:border-primary/50 transition-colors"
          >
            <div className="flex items-start gap-2">
              <GlobeIcon className="size-4 text-muted-foreground shrink-0 mt-0.5" />
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1.5">
                  <span className="text-sm font-medium truncate">{result.title}</span>
                  <ArrowSquareOutIcon className="size-3 text-muted-foreground shrink-0" />
                </div>
                {result.snippet && (
                  <p className="text-xs text-muted-foreground mt-0.5 line-clamp-2">{result.snippet}</p>
                )}
                <p className="text-[11px] text-muted-foreground/70 mt-0.5 truncate">{result.url}</p>
              </div>
            </div>
          </a>
        ))}
      </div>
    );
  }

  if (block.type === "diagram" && block.diagram_type === "timeline") {
    if (block.items.length === 0) return null;
    return (
      <div className="mt-3 p-4 rounded-lg border bg-background">
        {block.title && (
          <div className="flex items-center gap-2 mb-3 text-sm font-medium">
            <ClockCounterClockwiseIcon className="size-4" />
            {block.title}
          </div>
        )}
        <ol className="relative border-s border-border ps-4 space-y-3">
          {block.items.map((item, index) => (
            <li key={index} className="relative">
              <span className="absolute -start-[21px] top-1 size-2.5 rounded-full bg-primary" />
              <div className="text-sm font-medium">{item.label}</div>
              {item.date && <div className="text-xs text-muted-foreground">{item.date}</div>}
            </li>
          ))}
        </ol>
      </div>
    );
  }

  return null;
}

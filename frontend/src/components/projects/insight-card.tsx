import type { Icon as PhosphorIcon } from "@phosphor-icons/react";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

type Tone = "red" | "amber" | "blue" | "green";

const toneClasses: Record<Tone, string> = {
  red: "bg-red-500/10 text-red-600",
  amber: "bg-amber-500/10 text-amber-600",
  blue: "bg-blue-500/10 text-blue-600",
  green: "bg-green-500/10 text-green-600",
};

interface InsightCardProps {
  icon: PhosphorIcon;
  tone: Tone;
  label: string;
  headline: ReactNode;
  stake?: ReactNode;
  action?: ReactNode;
  footnote?: string;
  children?: ReactNode;
  className?: string;
}

// One insight: what it means in plain words, what is at stake, one action.
// The law is a footnote for the lawyers in the room, never the headline.
export function InsightCard({
  icon: Icon,
  tone,
  label,
  headline,
  stake,
  action,
  footnote,
  children,
  className,
}: InsightCardProps) {
  return (
    <article className={cn("p-5 border rounded-xl shadow-island bg-card flex flex-col gap-3", className)}>
      <div className="flex items-center gap-2">
        <span className={cn("size-8 rounded-full flex items-center justify-center", toneClasses[tone])}>
          <Icon className="size-4" weight="bold" />
        </span>
        <span className="text-xs font-medium text-muted-foreground uppercase tracking-wide">{label}</span>
      </div>
      <p className="text-base font-semibold leading-snug">{headline}</p>
      {stake && <p className="text-sm text-muted-foreground">{stake}</p>}
      {children}
      <div className="mt-auto flex items-end justify-between gap-3 pt-1">
        {footnote ? <span className="text-[11px] text-muted-foreground/80">{footnote}</span> : <span />}
        {action}
      </div>
    </article>
  );
}

import type { CSSProperties } from "react";
import { type Icon as PhosphorIcon } from "@phosphor-icons/react";
import { cn } from "@/lib/utils";

export type Motif = {
  icon?: PhosphorIcon;
  logo?: boolean;
  size: number;
  top?: string;
  bottom?: string;
  left?: string;
  right?: string;
  rotate?: number;
  opacity?: number;
  className?: string;
};

// A scattered layer of faint brand/security motifs (logo mark, lock,
// shield, key...) at varying sizes — decorative background texture for
// sections that would otherwise be a flat fill.
function BackgroundMotifs({ items }: { items: Motif[] }) {
  return (
    <>
      {items.map((m, i) => {
        const style: CSSProperties = {
          position: "absolute",
          top: m.top,
          bottom: m.bottom,
          left: m.left,
          right: m.right,
          width: m.size,
          height: m.size,
          opacity: m.opacity ?? 0.12,
          transform: `rotate(${m.rotate ?? 0}deg)`,
        };

        if (m.logo) {
          return (
            <img
              key={i}
              src="logo-square.svg"
              style={style}
              className={cn("pointer-events-none", m.className)}
            />
          );
        }

        const Icon = m.icon!;
        return (
          <div
            key={i}
            style={style}
            className={cn("pointer-events-none text-primary", m.className)}
          >
            <Icon size={m.size} />
          </div>
        );
      })}
    </>
  );
}

export default BackgroundMotifs;

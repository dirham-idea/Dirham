import { motion } from "motion/react";
import { type Icon as PhosphorIcon } from "@phosphor-icons/react";

interface ScanningDocumentProps {
  badgeIcon: PhosphorIcon;
}

const LINE_WIDTHS = ["70%", "90%", "55%", "80%", "40%", "85%", "60%"];

export function ScanningDocument({ badgeIcon: Badge }: ScanningDocumentProps) {
  return (
    <div className="relative mx-auto mb-2 h-36 w-28">
      {/* Ambient glow behind the page, breathing slowly */}
      <motion.div
        className="absolute inset-0 rounded-3xl bg-linear-to-br from-primary to-secondary blur-2xl"
        animate={{ opacity: [0.25, 0.45, 0.25] }}
        transition={{ duration: 2.4, repeat: Infinity, ease: "easeInOut" }}
      />

      {/* The "page" itself */}
      <div className="relative h-36 w-28 rounded-xl border border-border bg-card shadow-lg overflow-hidden">
        <div className="absolute inset-0 flex flex-col gap-2 p-3 pt-4">
          {LINE_WIDTHS.map((w, i) => (
            <div
              key={i}
              className="h-1.5 rounded-full bg-muted"
              style={{ width: w }}
            />
          ))}
        </div>

        {/* Scan beam sweeping down the page on loop */}
        <motion.div
          className="absolute inset-x-0 h-10 bg-linear-to-b from-transparent via-primary/25 to-transparent"
          initial={{ top: "-2.5rem" }}
          animate={{ top: "9rem" }}
          transition={{ duration: 1.8, repeat: Infinity, ease: "linear" }}
        />
        <motion.div
          className="absolute inset-x-0 h-px bg-primary shadow-[0_0_8px_1px] shadow-primary"
          initial={{ top: 0 }}
          animate={{ top: "144px" }}
          transition={{ duration: 1.8, repeat: Infinity, ease: "linear" }}
        />
      </div>

      {/* Badge icon pinned to the corner, pulsing gently */}
      <motion.div
        className="absolute -bottom-2 -right-2 flex size-10 items-center justify-center rounded-full bg-linear-to-br from-primary to-secondary shadow-lg ring-4 ring-background"
        animate={{ scale: [1, 1.08, 1] }}
        transition={{ duration: 1.6, repeat: Infinity, ease: "easeInOut" }}
      >
        <Badge className="size-5 text-primary-foreground" />
      </motion.div>
    </div>
  );
}

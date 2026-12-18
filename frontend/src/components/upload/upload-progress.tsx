import { motion } from "motion/react";
import { CheckCircleIcon, CircleNotchIcon, CloudArrowUpIcon, FileTextIcon } from "@phosphor-icons/react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatSeconds(s: number): string {
  if (s < 1) return "less than a second left";
  if (s < 60) return `about ${Math.ceil(s)} s left`;
  return `about ${Math.ceil(s / 60)} min left`;
}

interface UploadProgressProps {
  file: File;
  /** Bytes sent so far, as the browser reports them. */
  loaded: number;
  /** Total bytes of the request (the file plus its form fields). */
  total: number;
  onCancel: () => void;
}

/**
 * The upload step: real bytes sent, measured speed and time left, then a
 * plain "saving" state between the last byte and the server's answer.
 */
export default function UploadProgress({ file, loaded, total, onCancel }: UploadProgressProps) {
  const sent = total > 0 && loaded >= total;
  const percent = total > 0 ? Math.min(100, (loaded / total) * 100) : 0;

  // Speed over the last ~2 seconds of samples, so one slow chunk doesn't
  // swing the estimate.
  const samples = useRef<{ t: number; loaded: number }[]>([]);
  const [rate, setRate] = useState<number | null>(null);
  useEffect(() => {
    const now = performance.now();
    const list = samples.current;
    list.push({ t: now, loaded });
    while (list.length > 2 && now - list[0].t > 2000) list.shift();
    const first = list[0];
    const dt = (now - first.t) / 1000;
    if (dt > 0.25 && loaded > first.loaded) setRate((loaded - first.loaded) / dt);
  }, [loaded]);

  const remaining = rate && !sent ? (total - loaded) / rate : null;

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }}
      className="flex items-start justify-center pt-6"
    >
      <div className="w-full max-w-2xl rounded-2xl border bg-card p-8 shadow-island">
        <div className="flex items-start gap-4">
          <span
            className={cn(
              "grid size-12 shrink-0 place-items-center rounded-full transition-colors",
              sent ? "bg-primary text-primary-foreground" : "bg-primary/10 text-foreground"
            )}
          >
            {sent ? <CheckCircleIcon className="size-6" weight="bold" /> : <CloudArrowUpIcon className="size-6" />}
          </span>
          <div className="min-w-0 flex-1">
            <h2 className="font-title text-xl font-bold">{sent ? "File uploaded" : "Uploading your contract"}</h2>
            <p className="mt-0.5 text-sm text-muted-foreground" aria-live="polite">
              {sent
                ? "The server is storing it. Reading the clauses starts next."
                : "Keep this page open until the upload finishes."}
            </p>
          </div>
        </div>

        <div className="mt-7 rounded-xl border bg-background/60 p-4">
          <div className="flex items-center gap-3">
            <FileTextIcon className="size-5 shrink-0 text-muted-foreground" />
            <span className="min-w-0 flex-1 truncate text-sm font-medium" title={file.name}>
              {file.name}
            </span>
            <span className="shrink-0 text-sm font-semibold tabular-nums">{Math.floor(percent)}%</span>
          </div>

          <div
            role="progressbar"
            aria-label={`Uploading ${file.name}`}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={Math.floor(percent)}
            className="mt-3 h-2 overflow-hidden rounded-full bg-muted"
          >
            <motion.div
              className="h-full rounded-full bg-primary"
              initial={false}
              animate={{ width: `${percent}%` }}
              transition={{ duration: 0.2, ease: "linear" }}
            />
          </div>

          <div className="mt-2.5 flex flex-wrap items-center justify-between gap-x-4 gap-y-1 text-xs text-muted-foreground tabular-nums">
            <span>
              {formatBytes(Math.min(loaded, total))} of {formatBytes(total || file.size)}
            </span>
            {sent ? (
              <span className="flex items-center gap-1.5">
                <CircleNotchIcon className="size-3.5 motion-safe:animate-spin" />
                Waiting for the server
              </span>
            ) : (
              <span>
                {rate ? `${formatBytes(rate)}/s` : "Measuring speed"}
                {remaining !== null ? `, ${formatSeconds(remaining)}` : ""}
              </span>
            )}
          </div>
        </div>

        <div className="mt-6 flex justify-end">
          <Button variant="outline" onClick={onCancel} disabled={sent}>
            {sent ? "Can't cancel while saving" : "Cancel upload"}
          </Button>
        </div>
      </div>
    </motion.div>
  );
}

import { useCallback, useEffect, useRef, useState } from "react";
import type { DraftValues, TemplateExample, TemplateField } from "@/actions/drafting";

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** Fills the form from a worked example one field at a time, as if typed, so
 * the audience sees each value land in the contract and each rule react.
 * With reduced motion, the example is filled at once. */
export function useExamplePlayer({
  fields,
  defaults,
  setValues,
  onField,
}: {
  fields: TemplateField[]; // in form order
  defaults: DraftValues;
  setValues: (fn: (prev: DraftValues) => DraftValues) => void;
  onField: (key: string | null) => void;
}) {
  const [playing, setPlaying] = useState<string | null>(null);
  const run = useRef(0);
  useEffect(() => () => void (run.current += 1), []);

  const stop = useCallback(() => {
    run.current += 1;
    setPlaying(null);
    onField(null);
  }, [onField]);

  const play = useCallback(
    async (example: TemplateExample) => {
      const id = ++run.current;
      const live = () => run.current === id;
      setPlaying(example.id);
      setValues(() => ({ ...defaults }));
      const instant = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      if (instant) {
        setValues((prev) => ({ ...prev, ...example.values }));
        setPlaying(null);
        return;
      }
      await sleep(350);
      for (const f of fields) {
        if (!live()) return;
        if (!(f.key in example.values)) continue;
        const target = String(example.values[f.key] ?? "");
        if (target === String(defaults[f.key] ?? "")) continue;
        onField(f.key);
        await sleep(220);
        if (f.type === "text" || f.type === "textarea") {
          // About half a second per field, whatever its length.
          const step = Math.max(1, Math.ceil(target.length / 28));
          for (let i = step; i < target.length + step; i += step) {
            if (!live()) return;
            setValues((prev) => ({ ...prev, [f.key]: target.slice(0, i) }));
            await sleep(18);
          }
        } else {
          setValues((prev) => ({ ...prev, [f.key]: target }));
        }
        await sleep(420);
      }
      if (!live()) return;
      onField(null);
      setPlaying(null);
    },
    [fields, defaults, setValues, onField],
  );

  return { playing, play, stop };
}

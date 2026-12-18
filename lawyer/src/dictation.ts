import { useCallback, useEffect, useRef, useState } from "react";

// The phone browser's own speech recognition: nothing is recorded and no
// audio goes through our servers. Where it doesn't exist the mic is disabled
// and says why.

type Result = ArrayLike<{ transcript: string }> & { isFinal: boolean };
type Recognition = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  start(): void;
  stop(): void;
  onresult: ((e: { resultIndex: number; results: ArrayLike<Result> }) => void) | null;
  onend: (() => void) | null;
  onerror: ((e: { error: string }) => void) | null;
};

const Cls = (): (new () => Recognition) | null => {
  const w = window as unknown as Record<string, unknown>;
  return (w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null) as (new () => Recognition) | null;
};

export const LANGS = [
  { code: "fr-FR", label: "Français" },
  { code: "ar-DZ", label: "العربية" },
] as const;

export function useDictation(onText: (text: string) => void) {
  const supported = Cls() !== null;
  const [listening, setListening] = useState(false);
  const [interim, setInterim] = useState("");
  const [error, setError] = useState<string | null>(null);
  const rec = useRef<Recognition | null>(null);
  const wanted = useRef(false);
  const cb = useRef(onText);
  cb.current = onText;

  const stop = useCallback(() => {
    wanted.current = false;
    rec.current?.stop();
  }, []);

  const start = useCallback((lang: string) => {
    const C = Cls();
    if (!C) return;
    setError(null);
    const r = new C();
    r.lang = lang;
    r.continuous = true;
    r.interimResults = true;
    r.onresult = (e) => {
      let pending = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i];
        if (res.isFinal) cb.current(res[0].transcript.trim());
        else pending += res[0].transcript;
      }
      setInterim(pending);
    };
    r.onerror = (e) => {
      if (e.error === "not-allowed" || e.error === "service-not-allowed") {
        wanted.current = false;
        setError("L'accès au micro a été refusé.");
      } else if (e.error !== "no-speech" && e.error !== "aborted") {
        setError(`La dictée s'est arrêtée (${e.error}).`);
      }
    };
    // Phones end a session after a silence: restart until the lawyer stops.
    r.onend = () => {
      setInterim("");
      if (wanted.current) {
        try {
          r.start();
          return;
        } catch {
          /* fall through */
        }
      }
      setListening(false);
    };
    rec.current = r;
    wanted.current = true;
    try {
      r.start();
      setListening(true);
    } catch {
      setError("La dictée n'a pas pu démarrer.");
    }
  }, []);

  useEffect(() => stop, [stop]);
  return { supported, listening, interim, error, start, stop };
}

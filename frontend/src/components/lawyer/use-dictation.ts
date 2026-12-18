import { useCallback, useEffect, useRef, useState } from "react";

// The browser's own speech recognition (Chrome/Edge/Safari on the phone):
// no audio leaves the device through our backend, and nothing is recorded.
// Where it doesn't exist the mic button is disabled with a reason.

type Recognition = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  start: () => void;
  stop: () => void;
  onresult: ((e: { resultIndex: number; results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }> }) => void) | null;
  onend: (() => void) | null;
  onerror: ((e: { error: string }) => void) | null;
};

function recognitionClass(): (new () => Recognition) | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as Record<string, unknown>;
  return (w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null) as (new () => Recognition) | null;
}

export const DICTATION_LANGS = [
  { code: "fr-FR", label: "Français" },
  { code: "ar-DZ", label: "العربية" },
] as const;

export function useDictation(onFinal: (text: string) => void) {
  const supported = recognitionClass() !== null;
  const [listening, setListening] = useState(false);
  const [interim, setInterim] = useState("");
  const [error, setError] = useState<string | null>(null);
  const rec = useRef<Recognition | null>(null);
  const wanted = useRef(false);
  const final = useRef(onFinal);
  final.current = onFinal;

  const stop = useCallback(() => {
    wanted.current = false;
    rec.current?.stop();
  }, []);

  const start = useCallback((lang: string) => {
    const Cls = recognitionClass();
    if (!Cls) return;
    setError(null);
    const r = new Cls();
    r.lang = lang;
    r.continuous = true;
    r.interimResults = true;
    r.onresult = (e) => {
      let pending = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i];
        if (res.isFinal) final.current(res[0].transcript.trim());
        else pending += res[0].transcript;
      }
      setInterim(pending);
    };
    r.onerror = (e) => {
      if (e.error === "not-allowed") setError("Microphone access was refused.");
      else if (e.error !== "no-speech" && e.error !== "aborted") setError(`Dictation stopped (${e.error}).`);
      if (e.error === "not-allowed") wanted.current = false;
    };
    // Mobile browsers end a session after a silence: restart while the
    // lawyer hasn't pressed stop.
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
    r.start();
    setListening(true);
  }, []);

  useEffect(() => stop, [stop]);

  return { supported, listening, interim, error, start, stop };
}

import { useEffect, useRef, useState } from "react";

// The meeting is recorded on the phone and sent whole to the backend, which
// transcribes it (Whisper) and fills the documents. Safari records mp4,
// Chrome and Firefox webm/ogg: take the first the browser can make.
const TYPES = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"];

export const LANGS = [
  { code: "fr", label: "Français" },
  { code: "ar", label: "العربية" },
  { code: null, label: "Auto" },
] as const;

export function useRecorder() {
  const supported = typeof window !== "undefined" && "MediaRecorder" in window && !!navigator.mediaDevices?.getUserMedia;
  const [recording, setRecording] = useState(false);
  const [paused, setPaused] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [audio, setAudio] = useState<Blob | null>(null);
  const [error, setError] = useState<string | null>(null);
  const rec = useRef<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);

  useEffect(() => {
    if (!recording || paused) return;
    const t = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [recording, paused]);

  useEffect(() => () => rec.current?.stream.getTracks().forEach((t) => t.stop()), []);

  async function start() {
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
      const mimeType = TYPES.find((t) => MediaRecorder.isTypeSupported(t));
      const r = new MediaRecorder(stream, mimeType ? { mimeType, audioBitsPerSecond: 32000 } : undefined);
      // A new recording replaces the previous one only once it has started.
      chunks.current = [];
      setAudio(null);
      setSeconds(0);
      r.ondataavailable = (e) => e.data.size && chunks.current.push(e.data);
      r.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        setAudio(new Blob(chunks.current, { type: r.mimeType || mimeType || "audio/webm" }));
        setRecording(false);
        setPaused(false);
      };
      r.start(5000);
      rec.current = r;
      setRecording(true);
    } catch (e) {
      setError(
        (e as DOMException)?.name === "NotAllowedError"
          ? "Le micro est refusé : autorisez-le dans les réglages du navigateur."
          : "Le micro n'a pas pu démarrer.",
      );
    }
  }

  const stop = () => rec.current?.state !== "inactive" && rec.current?.stop();
  const togglePause = () => {
    if (!rec.current) return;
    if (rec.current.state === "recording") (rec.current.pause(), setPaused(true));
    else if (rec.current.state === "paused") (rec.current.resume(), setPaused(false));
  };
  const discard = () => (setAudio(null), setSeconds(0));

  return { supported, recording, paused, seconds, audio, error, start, stop, togglePause, discard };
}

export const clock = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

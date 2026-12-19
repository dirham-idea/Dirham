import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
// The SDK is loaded when listening starts: it is most of the app's weight.
import type { Conversation, RealtimeConnection } from "@elevenlabs/client";
import { api, errorText, type LegalCase, type Speaker } from "./api";
import { FALLBACK_MS, SCRIPT, matchLine } from "./demo";

// The live interview, as the screen drives it. Real use: the browser streams
// the mic to ElevenLabs Scribe Realtime (single-use token from our backend);
// each finished sentence is saved to the case, and ~4 s after the last one
// the backend's reader fills the form. Demo: an ElevenLabs voice agent is the
// lawyer and the presenter the client; the agent's own transcripts of both
// sides feed the same reader, sooner after each client turn.

export type LiveStatus = "idle" | "connecting" | "listening" | "paused" | "ending" | "error";

const READ_DELAY = { live: 4000, demo: 1200 };

export function useLiveInterview(c: LegalCase | undefined, demo: boolean) {
  const qc = useQueryClient();
  const id = c?.id;
  const [status, setStatus] = useState<LiveStatus>("idle");
  const [error, setError] = useState<string | null>(null);
  const [partial, setPartial] = useState("");
  const [speaking, setSpeaking] = useState(false); // the demo lawyer is talking
  const [reading, setReading] = useState(false);
  const [readFailed, setReadFailed] = useState(false);
  const [scriptAt, setScriptAt] = useState(0);
  const [fallbackType, setFallbackType] = useState<string | null>(null);
  const [seconds, setSeconds] = useState(0);

  const latest = useRef(c);
  latest.current = c;
  const scribe = useRef<RealtimeConnection | null>(null);
  const agent = useRef<Awaited<ReturnType<(typeof Conversation)["startSession"]>> | null>(null);
  const chain = useRef<Promise<unknown>>(Promise.resolve());
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const inflight = useRef(false);
  const again = useRef(false);
  const lastRead = useRef(0);
  const scriptRef = useRef(0);

  useEffect(() => {
    if (status !== "listening") return;
    const t = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [status]);

  // Leaving the screen ends the session, never the case.
  useEffect(() => () => void (scribe.current?.close(), agent.current?.endSession()), []);

  const put = (u: LegalCase) => {
    qc.setQueryData(["case", u.id], u);
    qc.invalidateQueries({ queryKey: ["cases"] });
  };

  async function read() {
    if (!id) return;
    if (inflight.current) return void (again.current = true);
    inflight.current = true;
    setReading(true);
    try {
      put(await api.liveRead(id));
      lastRead.current = Date.now();
      setReadFailed(false);
    } catch {
      setReadFailed(true);
    } finally {
      inflight.current = false;
      setReading(false);
      if (again.current) (again.current = false), void read();
    }
  }

  const schedule = () => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(read, demo ? READ_DELAY.demo : READ_DELAY.live);
  };

  // Lines are saved one after the other, in the order they were heard.
  function heard(speaker: Speaker | null, text: string) {
    const t = text.trim();
    if (!id || !t) return;
    const prev = chain.current;
    chain.current = prev
      .then(() => api.transcribe(id, [{ speaker, text: t }]))
      .then(put)
      .catch((e) => setError(`Une phrase n'a pas été enregistrée : ${errorText(e)}`));
    if (speaker !== "lawyer") schedule();
    if (demo && speaker === "client") demoLine(t);
  }

  // Demo only: which script line the client just said, and the safety net if
  // the reader hasn't answered after FALLBACK_MS.
  function demoLine(text: string) {
    const m = matchLine(text, scriptRef.current);
    const i = m >= 0 ? m : scriptRef.current;
    if (i >= SCRIPT.length) return;
    scriptRef.current = i + 1;
    setScriptAt(i + 1);
    const at = Date.now();
    setTimeout(() => {
      const cur = latest.current;
      if (!cur || lastRead.current > at) return;
      const line = SCRIPT[i];
      if (line.caseType && !cur.case_type) setFallbackType(line.caseType);
      const fields = { ...cur.fields };
      let changed = false;
      for (const [k, v] of Object.entries(line.fills)) {
        if (cur.field_sources[k] === "lawyer" || (fields[k] && k !== "facts_summary")) continue;
        fields[k] = v;
        changed = true;
      }
      if (changed) void api.update(cur.id, { fields, fill_source: "ai" }).then(put).catch(() => undefined);
    }, FALLBACK_MS);
  }

  async function start() {
    if (!id) return;
    setError(null);
    setStatus("connecting");
    try {
      const { CommitStrategy, Conversation, RealtimeEvents, Scribe } = await import("@elevenlabs/client");
      if (demo) {
        const { signed_url } = await api.demoAgent();
        await navigator.mediaDevices.getUserMedia({ audio: true }).then((s) => s.getTracks().forEach((t) => t.stop()));
        agent.current = await Conversation.startSession({
          signedUrl: signed_url,
          onConnect: () => setStatus("listening"),
          onMessage: (m) => heard(m.role === "agent" || m.source === "ai" ? "lawyer" : "client", m.message),
          onModeChange: ({ mode }) => setSpeaking(mode === "speaking"),
          onError: (msg, ctx) => (console.error("[live] agent error", msg, ctx), setError(`L'avocat virtuel : ${msg}`)),
          onDisconnect: () => {
            agent.current = null;
            setSpeaking(false);
            setStatus((s) => (s === "listening" ? "paused" : s));
          },
        });
      } else {
        const { token } = await api.scribeToken();
        const conn = Scribe.connect({
          token,
          modelId: "scribe_v2_realtime",
          commitStrategy: CommitStrategy.VAD,
          microphone: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
        });
        conn.on(RealtimeEvents.SESSION_STARTED, () => setStatus("listening"));
        conn.on(RealtimeEvents.PARTIAL_TRANSCRIPT, (d: { text?: string }) => setPartial(d.text ?? ""));
        conn.on(RealtimeEvents.COMMITTED_TRANSCRIPT, (d: { text?: string }) => {
          setPartial("");
          heard(null, d.text ?? "");
        });
        conn.on(RealtimeEvents.ERROR, (e: { error?: string; message?: string }) =>
          setError(e?.error ?? e?.message ?? "L'écoute s'est interrompue."),
        );
        conn.on(RealtimeEvents.CLOSE, () => {
          scribe.current = null;
          setPartial("");
          setStatus((s) => (s === "listening" || s === "connecting" ? "paused" : s));
        });
        scribe.current = conn;
      }
    } catch (e) {
      console.error("[live] start failed", e);
      setStatus("error");
      setError(
        (e as DOMException)?.name === "NotAllowedError"
          ? "Le micro est refusé : autorisez-le dans les réglages du navigateur."
          : `L'écoute n'a pas pu démarrer. ${errorText(e)}`,
      );
    }
  }

  async function pause() {
    scribe.current?.commit();
    scribe.current?.close();
    scribe.current = null;
    await agent.current?.endSession();
    agent.current = null;
    setPartial("");
    setSpeaking(false);
    setStatus("paused");
  }

  /** Stops listening, saves the last lines and reads them once more. */
  async function finish(): Promise<LegalCase | undefined> {
    setStatus("ending");
    await pause();
    setStatus("ending");
    if (timer.current) clearTimeout(timer.current);
    await chain.current;
    if (latest.current?.transcript.length) await read();
    return latest.current;
  }

  return { status, error, partial, speaking, reading, readFailed, scriptAt, fallbackType, seconds, start, pause, finish };
}

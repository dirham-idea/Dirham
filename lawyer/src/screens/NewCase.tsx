import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { MicrophoneIcon, PauseIcon, PlayIcon, StopIcon, TrashIcon } from "@phosphor-icons/react";
import { api, errorText } from "../api";
import { LANGS, clock, useRecorder } from "../recorder";
import { navigate } from "../router";
import { BottomBar, Button, Header, cx } from "../ui";

// A meeting can be cut short (a call, a lost signal, a locked phone): the
// typed notes stay on this phone until the case exists.
const DRAFT = "dirham-avocat:draft";
const loadDraft = (): { client: string; notes: string } => {
  try {
    return { client: "", notes: "", ...JSON.parse(localStorage.getItem(DRAFT) ?? "{}") };
  } catch {
    return { client: "", notes: "" };
  }
};

export function NewCaseScreen() {
  const qc = useQueryClient();
  const [client, setClient] = useState(() => loadDraft().client);
  const [notes, setNotes] = useState(() => loadDraft().notes);
  const [lang, setLang] = useState<string | null>("fr");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const rec = useRecorder();

  useEffect(() => localStorage.setItem(DRAFT, JSON.stringify({ client, notes })), [client, notes]);

  async function finish() {
    setError(null);
    setBusy("Création du dossier…");
    try {
      const c = await api.create(client.trim(), notes);
      localStorage.removeItem(DRAFT);
      qc.invalidateQueries({ queryKey: ["cases"] });
      if (rec.audio) {
        setBusy("Envoi de l'enregistrement…");
        await api.record(c.id, rec.audio, lang);
      } else {
        await api.analyze(c.id);
      }
      navigate(`/cases/${c.id}`, true);
    } catch (e) {
      setError(errorText(e));
      setBusy(null);
    }
  }

  const missing = !client.trim()
    ? "Indiquez le nom du client."
    : rec.recording
      ? "Arrêtez l'enregistrement pour terminer."
      : !rec.audio && !notes.trim()
        ? "Enregistrez l'entretien ou notez-le."
        : null;

  return (
    <>
      <Header title="Entretien" back="/" sub="Enregistrez le client. Dirham remplit les documents." />

      <div className="flex flex-col gap-5 pb-44">
        <label className="flex flex-col gap-1.5">
          <span className="text-[14px] font-medium text-ink-soft">Client</span>
          <input
            dir="auto"
            value={client}
            onChange={(e) => setClient(e.target.value)}
            placeholder="Nom et prénom"
            autoComplete="off"
            className="h-14 rounded-2xl border border-line bg-sheet px-4 text-[18px] outline-none focus:border-gold"
          />
        </label>

        <section aria-label="Enregistrement" className="flex flex-col items-center gap-4 rounded-3xl border border-line bg-sheet px-5 py-7">
          <div role="group" aria-label="Langue parlée" className="flex rounded-full bg-line/60 p-0.5">
            {LANGS.map((l) => (
              <button
                key={l.label}
                type="button"
                aria-pressed={lang === l.code}
                disabled={rec.recording}
                onClick={() => setLang(l.code)}
                className={cx("rounded-full px-3.5 py-1.5 text-[13px] font-medium disabled:opacity-50", lang === l.code ? "bg-sheet shadow-sm" : "text-ink-soft")}
              >
                {l.label}
              </button>
            ))}
          </div>

          <p aria-live="polite" className={cx("font-serif text-[44px] leading-none tabular-nums", rec.recording ? "text-ink" : "text-ink-soft/60")}>
            {clock(rec.seconds)}
          </p>

          <div className="flex items-center gap-5">
            {rec.recording && (
              <button
                type="button"
                onClick={rec.togglePause}
                aria-label={rec.paused ? "Reprendre" : "Pause"}
                className="flex size-14 items-center justify-center rounded-full border border-line bg-paper"
              >
                {rec.paused ? <PlayIcon size={22} weight="fill" /> : <PauseIcon size={22} weight="fill" />}
              </button>
            )}
            <button
              type="button"
              disabled={!rec.supported || !!busy}
              onClick={() => (rec.recording ? rec.stop() : rec.start())}
              aria-pressed={rec.recording}
              aria-label={rec.recording ? "Arrêter l'enregistrement" : "Enregistrer"}
              className={cx(
                "relative flex size-20 items-center justify-center rounded-full transition-colors disabled:opacity-40",
                rec.recording ? "bg-danger text-sheet" : "bg-ink text-gold-bright",
              )}
            >
              {rec.recording && !rec.paused && <span aria-hidden className="absolute inset-0 animate-ping rounded-full bg-danger/25" />}
              {rec.recording ? <StopIcon size={30} weight="fill" /> : <MicrophoneIcon size={32} weight="fill" />}
            </button>
            {rec.audio && !rec.recording && (
              <button
                type="button"
                onClick={rec.discard}
                aria-label="Effacer l'enregistrement"
                className="flex size-14 items-center justify-center rounded-full border border-line bg-paper text-ink-soft"
              >
                <TrashIcon size={22} />
              </button>
            )}
          </div>

          <p aria-live="polite" className="text-center text-[14px] text-ink-soft">
            {!rec.supported
              ? "Ce navigateur n'enregistre pas : notez au clavier."
              : rec.error
                ? rec.error
                : rec.recording
                  ? rec.paused ? "En pause." : "Enregistrement… touchez le carré pour arrêter."
                  : rec.audio
                    ? `Enregistrement prêt (${clock(rec.seconds)}). Il sera transcrit sur le serveur.`
                    : "Touchez pour enregistrer l'entretien."}
          </p>
        </section>

        <label className="flex flex-col gap-1.5">
          <span className="text-[14px] font-medium text-ink-soft">Notes (facultatif)</span>
          <textarea
            dir="auto"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Ce que vous voulez ajouter à l'enregistrement…"
            className="min-h-32 resize-none rounded-3xl border border-line bg-sheet px-5 py-4 font-serif text-[18px] leading-8 outline-none placeholder:font-sans placeholder:text-[15px] placeholder:text-ink-soft/70 focus:border-gold"
          />
        </label>
      </div>

      <BottomBar>
        <div className="flex flex-1 flex-col gap-2">
          {error && <p role="alert" className="text-[14px] text-danger">{error}</p>}
          <Button big disabled={!!missing || !!busy} onClick={finish} className="w-full">
            {busy ?? "Terminer l'entretien"}
          </Button>
          {missing && !busy && <p className="text-center text-[13px] text-ink-soft">{missing}</p>}
        </div>
      </BottomBar>
    </>
  );
}

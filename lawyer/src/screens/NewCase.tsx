import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { MicrophoneIcon, StopIcon } from "@phosphor-icons/react";
import { api, errorText } from "../api";
import { LANGS, useDictation } from "../dictation";
import { navigate } from "../router";
import { BottomBar, Button, Header, cx } from "../ui";

// A meeting can be cut short (a call, a lost signal, a locked phone): the
// notes stay on this phone until the case exists.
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
  const [lang, setLang] = useState<string>(LANGS[0].code);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const mic = useDictation((t) => setNotes((n) => (!n || /\s$/.test(n) ? n + t : `${n} ${t}`)));

  useEffect(() => localStorage.setItem(DRAFT, JSON.stringify({ client, notes })), [client, notes]);

  async function finish() {
    mic.stop();
    setBusy(true);
    setError(null);
    try {
      const c = await api.create(client.trim(), notes);
      localStorage.removeItem(DRAFT);
      if (notes.trim()) await api.analyze(c.id).catch(() => undefined);
      qc.invalidateQueries({ queryKey: ["cases"] });
      navigate(`/cases/${c.id}`, true);
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  }

  const missing = !client.trim() ? "Indiquez le nom du client." : !notes.trim() ? "Les notes sont vides." : null;

  return (
    <>
      <Header title="Entretien" back="/" sub="Écoutez, dictez ou notez. Le tri se fait après." />

      <div className="flex flex-col gap-4 pb-40">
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

        <div className="flex flex-col gap-1.5">
          <div className="flex items-center justify-between">
            <label htmlFor="notes" className="text-[14px] font-medium text-ink-soft">
              Ce que dit le client
            </label>
            <div role="group" aria-label="Langue de la dictée" className="flex rounded-full bg-line/60 p-0.5">
              {LANGS.map((l) => (
                <button
                  key={l.code}
                  type="button"
                  aria-pressed={lang === l.code}
                  disabled={mic.listening}
                  onClick={() => setLang(l.code)}
                  className={cx("rounded-full px-3 py-1.5 text-[13px] font-medium disabled:opacity-50", lang === l.code ? "bg-sheet shadow-sm" : "text-ink-soft")}
                >
                  {l.label}
                </button>
              ))}
            </div>
          </div>
          <div className="rounded-3xl border border-line bg-sheet focus-within:border-gold">
            <textarea
              id="notes"
              dir="auto"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Les faits, les dates, les montants, la partie adverse, ce que le client attend…"
              className="block min-h-[38dvh] w-full resize-none bg-transparent px-5 pt-4 font-serif text-[19px] leading-8 outline-none placeholder:font-sans placeholder:text-[16px] placeholder:leading-7 placeholder:text-ink-soft/70"
            />
            <p dir="auto" aria-live="polite" className="min-h-8 px-5 pb-4 font-serif text-[19px] italic leading-8 text-ink-soft">
              {mic.interim}
            </p>
          </div>
        </div>

        <div className="flex flex-col items-center gap-2 pt-2">
          <button
            type="button"
            disabled={!mic.supported}
            onClick={() => (mic.listening ? mic.stop() : mic.start(lang))}
            aria-pressed={mic.listening}
            aria-label={mic.listening ? "Arrêter la dictée" : "Dicter"}
            className={cx(
              "relative flex size-20 items-center justify-center rounded-full transition-colors disabled:opacity-40",
              mic.listening ? "bg-danger text-sheet" : "bg-ink text-gold-bright",
            )}
          >
            {mic.listening && <span aria-hidden className="absolute inset-0 animate-ping rounded-full bg-danger/30" />}
            {mic.listening ? <StopIcon size={30} weight="fill" /> : <MicrophoneIcon size={32} weight="fill" />}
          </button>
          <p aria-live="polite" className="text-[14px] text-ink-soft">
            {!mic.supported
              ? "Ce navigateur ne propose pas la dictée : notez au clavier."
              : mic.listening
                ? "J'écoute… touchez pour arrêter."
                : (mic.error ?? "Touchez pour dicter")}
          </p>
        </div>
      </div>

      <BottomBar>
        <div className="flex flex-1 flex-col gap-2">
          {error && <p role="alert" className="text-[14px] text-danger">{error}</p>}
          <Button big disabled={!!missing || busy} onClick={finish} className="w-full">
            {busy ? "Enregistrement…" : "Terminer l'entretien"}
          </Button>
          {missing && <p className="text-center text-[13px] text-ink-soft">{missing}</p>}
        </div>
      </BottomBar>
    </>
  );
}

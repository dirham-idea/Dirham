import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { MicrophoneIcon, StopIcon, SparkleIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { legalCaseActions } from "@/actions/legal-cases";
import { extractErrorMessage } from "@/actions/api";
import { useCreateCase } from "@/actions/hooks/use-legal-cases";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { DICTATION_LANGS, useDictation } from "@/components/lawyer/use-dictation";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/lawyer/new")({
  component: NewConsultation,
});

// A meeting can be interrupted (call, lost signal, locked phone): the note
// is kept on this device until the case is created.
const DRAFT_KEY = "dirham-lawyer:draft";

function loadDraft(): { client: string; notes: string } {
  try {
    return { client: "", notes: "", ...JSON.parse(localStorage.getItem(DRAFT_KEY) ?? "{}") };
  } catch {
    return { client: "", notes: "" };
  }
}

function NewConsultation() {
  const navigate = useNavigate();
  const [client, setClient] = useState(() => loadDraft().client);
  const [notes, setNotes] = useState(() => loadDraft().notes);
  const [lang, setLang] = useState<string>(DICTATION_LANGS[0].code);
  const create = useCreateCase();
  const [analyzing, setAnalyzing] = useState(false);

  const dictation = useDictation((text) => setNotes((n) => (n && !n.endsWith("\n") && !n.endsWith(" ") ? `${n} ${text}` : n + text)));

  useEffect(() => {
    localStorage.setItem(DRAFT_KEY, JSON.stringify({ client, notes }));
  }, [client, notes]);

  const canSave = client.trim().length > 0;
  const busy = create.isPending || analyzing;

  async function save(analyze: boolean) {
    dictation.stop();
    const c = await create.mutateAsync({ client_name: client.trim(), intake_text: notes });
    localStorage.removeItem(DRAFT_KEY);
    if (analyze && notes.trim()) {
      setAnalyzing(true);
      try {
        await legalCaseActions.analyze(c.id);
      } catch (e) {
        toast.error(extractErrorMessage(e));
      } finally {
        setAnalyzing(false);
      }
    }
    navigate({ to: "/lawyer/cases/$id", params: { id: c.id } });
  }

  return (
    <div className="flex flex-col gap-4 pt-2">
      <h1 className="font-title text-2xl font-bold text-balance">Nouvelle consultation</h1>

      <label className="flex flex-col gap-1.5">
        <span className="text-sm font-medium">Client</span>
        <input
          dir="auto"
          value={client}
          onChange={(e) => setClient(e.target.value)}
          placeholder="Nom et prénom"
          autoComplete="off"
          className="h-12 rounded-xl border border-input bg-card px-4 text-base outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50"
        />
      </label>

      <div className="flex flex-col gap-1.5">
        <div className="flex items-center justify-between">
          <label htmlFor="notes" className="text-sm font-medium">
            Ce que dit le client
          </label>
          <div role="group" aria-label="Langue de la dictée" className="flex rounded-full bg-card p-0.5">
            {DICTATION_LANGS.map((l) => (
              <button
                key={l.code}
                type="button"
                aria-pressed={lang === l.code}
                disabled={dictation.listening}
                onClick={() => setLang(l.code)}
                className={cn(
                  "rounded-full px-3 py-1 text-xs font-medium outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:opacity-50",
                  lang === l.code ? "bg-secondary text-secondary-foreground" : "text-muted-foreground",
                )}
              >
                {l.label}
              </button>
            ))}
          </div>
        </div>
        <div className="relative rounded-2xl border border-input bg-card focus-within:border-ring focus-within:ring-[3px] focus-within:ring-ring/50">
          <textarea
            id="notes"
            dir="auto"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Faits, dates, montants, la partie adverse, ce que le client demande…"
            className="block min-h-[40dvh] w-full resize-none bg-transparent px-4 pb-16 pt-3 text-base leading-7 outline-none [field-sizing:content]"
          />
          {dictation.interim && (
            <p dir="auto" aria-live="polite" className="px-4 pb-16 -mt-14 text-base italic leading-7 text-muted-foreground">
              {dictation.interim}
            </p>
          )}
          <div className="absolute inset-x-3 bottom-3 flex items-center gap-2">
            <MicButton dictation={dictation} lang={lang} />
            <span aria-live="polite" className="text-sm text-muted-foreground">
              {dictation.listening ? "Dictée en cours…" : dictation.error ?? ""}
            </span>
          </div>
        </div>
        <p className="text-xs text-muted-foreground">
          Gardé sur ce téléphone jusqu'à l'enregistrement. La dictée utilise la reconnaissance vocale du navigateur.
        </p>
      </div>

      <div className="sticky bottom-0 -mx-4 flex flex-col gap-2 bg-background px-4 pt-3 pb-[calc(env(safe-area-inset-bottom)+92px)] shadow-[0_-12px_16px_-8px_var(--background)]">
        <DisabledReason reason={!canSave ? "Indiquez le nom du client" : !notes.trim() ? "Les notes sont vides" : null}>
          <Button className="h-12 w-full text-base" disabled={!canSave || !notes.trim() || busy} onClick={() => save(true)}>
            <SparkleIcon weight="fill" />
            {analyzing ? "Envoi…" : "Surligner les points importants"}
          </Button>
        </DisabledReason>
        <Button variant="outline" className="h-11 w-full bg-card" disabled={!canSave || busy} onClick={() => save(false)}>
          Enregistrer sans analyser
        </Button>
      </div>
    </div>
  );
}

function MicButton({ dictation, lang }: { dictation: ReturnType<typeof useDictation>; lang: string }) {
  const button = (
    <button
      type="button"
      disabled={!dictation.supported}
      aria-label={dictation.listening ? "Arrêter la dictée" : "Dicter"}
      aria-pressed={dictation.listening}
      onClick={() => (dictation.listening ? dictation.stop() : dictation.start(lang))}
      className={cn(
        "flex size-11 items-center justify-center rounded-full outline-none transition-colors focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:opacity-50",
        dictation.listening ? "bg-destructive text-white" : "bg-primary text-primary-foreground",
      )}
    >
      {dictation.listening ? <StopIcon weight="fill" className="size-5" /> : <MicrophoneIcon weight="fill" className="size-5" />}
    </button>
  );
  if (dictation.supported) return button;
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span tabIndex={0}>{button}</span>
      </TooltipTrigger>
      <TooltipContent>Ce navigateur ne propose pas la dictée</TooltipContent>
    </Tooltip>
  );
}

function DisabledReason({ reason, children }: { reason: string | null; children: React.ReactNode }) {
  if (!reason) return <>{children}</>;
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span tabIndex={0} className="block">{children}</span>
      </TooltipTrigger>
      <TooltipContent>{reason}</TooltipContent>
    </Tooltip>
  );
}

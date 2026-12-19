import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeftIcon,
  CheckIcon,
  ChatCircleDotsIcon,
  MicrophoneIcon,
  PauseIcon,
  SparkleIcon,
  WarningIcon,
} from "@phosphor-icons/react";
import { api, errorText, type CaseField, type CaseType, type LegalCase } from "../api";
import { DEMO_CLIENT, SCRIPT } from "../demo";
import { useLiveInterview } from "../live";
import { clock } from "../recorder";
import { navigate } from "../router";
import { Button, Failure, Skeleton, cx } from "../ui";
import { useCatalog } from "./Cases";

// The interview, live: the conversation on one side, the case filling itself
// on the other (stacked on a phone). The lawyer can type in any field at any
// time; what they type is theirs and the reader never overwrites it.

export function InterviewScreen({ id, demo }: { id: string; demo: boolean }) {
  const q = useQuery({ queryKey: ["case", id], queryFn: () => api.case(id) });
  const catalog = useCatalog();
  if (q.isPending || catalog.isPending) return <div className="pt-6"><Skeleton h={180} n={2} /></div>;
  if (q.isError || catalog.isError) {
    return <div className="pt-6"><Failure text={`L'entretien n'a pas pu être chargé. ${errorText(q.error ?? catalog.error)}`} retry={() => q.refetch()} /></div>;
  }
  return <Interview c={q.data} types={catalog.data.case_types} demo={demo} />;
}

function Interview({ c, types, demo }: { c: LegalCase; types: CaseType[]; demo: boolean }) {
  const qc = useQueryClient();
  const live = useLiveInterview(c, demo);
  const [leaving, setLeaving] = useState(false);
  const proposed = c.case_type ? null : (c.analysis.suggested_case_type ?? live.fallbackType);
  const type = types.find((t) => t.slug === c.case_type) ?? null;
  const on = live.status === "listening" || live.status === "connecting";
  const opened = c.status === "opened";

  async function finish() {
    setLeaving(true);
    const last = await live.finish();
    if (last && demo) {
      const name = last.fields.client_name || "Karim Belaïd";
      const u = await api
        .update(last.id, {
          client_name: `${name} · démo`,
          ...(last.case_type ? {} : proposed ? { case_type: proposed } : {}),
        })
        .catch(() => last);
      qc.setQueryData(["case", u.id], u);
    }
    qc.invalidateQueries({ queryKey: ["cases"] });
    navigate(`/cases/${c.id}?step=facts`, true);
  }

  return (
    <div className="flex min-h-dvh flex-col">
      {demo && (
        <div className="-mx-5 mb-3 flex items-center justify-center gap-2 bg-ink px-5 py-2 text-[13px] font-medium tracking-wide text-gold-bright lg:-mx-8">
          <span className="rounded-full border border-gold-bright/40 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-[0.14em]">Démo</span>
          Conversation simulée · l'avocat est un agent vocal, le client lit le script
        </div>
      )}

      <header className="flex items-center gap-2 pb-4 pt-2">
        <button
          // Back is the browser's back: the interview was pushed from the
          // list or the case, so pushing here would make the two alternate.
          onClick={() => (on && live.pause(), history.length > 1 ? history.back() : navigate(demo ? "/" : `/cases/${c.id}`, true))}
          aria-label="Retour"
          className="-ms-2 flex size-11 shrink-0 items-center justify-center rounded-full active:bg-line/60"
        >
          <ArrowLeftIcon size={22} />
        </button>
        <div className="min-w-0 flex-1">
          <h1 dir="auto" className="truncate font-serif text-[28px] font-semibold leading-tight tracking-tight">
            {c.fields.client_name || (c.client_name === DEMO_CLIENT ? "Entretien" : c.client_name)}
          </h1>
          <p className="text-[14px] text-ink-soft">{type?.label ?? "Nature à préciser"} · entretien en direct</p>
        </div>
        <LiveBadge status={live.status} reading={live.reading} seconds={live.seconds} />
      </header>

      {(live.error || live.readFailed) && (
        <p role="alert" className="mb-3 flex items-start gap-2 rounded-2xl bg-k-claim-bg px-4 py-3 text-[14px] text-k-claim">
          <WarningIcon size={18} className="mt-0.5 shrink-0" />
          {live.error ?? "La lecture automatique a échoué : la conversation est bien enregistrée, les champs restent modifiables."}
        </p>
      )}

      <div className="grid flex-1 gap-5 pb-36 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)] lg:gap-8">
        <Conversation c={c} demo={demo} live={live} />
        <div className="flex flex-col gap-5">
          {c.alerts.map((a) => (
            <p key={a} className="flex items-start gap-2 rounded-2xl border border-k-date/20 bg-k-date-bg px-4 py-3 text-[14px] text-k-date">
              <WarningIcon size={18} weight="fill" className="mt-0.5 shrink-0" /> {a}
            </p>
          ))}
          <Suggestions c={c} />
          <CaseTypePicker c={c} types={types} proposed={proposed} disabled={opened} />
          <Form c={c} types={types} type={type} disabled={opened} />
        </div>
      </div>

      <div className="fixed inset-x-0 bottom-0 z-20 border-t border-line bg-paper/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center gap-3 px-5 pb-[max(env(safe-area-inset-bottom),16px)] pt-3 lg:px-8">
          <button
            type="button"
            disabled={opened || leaving || live.status === "connecting" || live.status === "ending"}
            onClick={() => (on ? live.pause() : live.start())}
            aria-pressed={on}
            aria-label={on ? "Mettre en pause l'écoute" : "Écouter"}
            className={cx(
              "relative flex size-14 shrink-0 items-center justify-center rounded-full transition-colors disabled:opacity-40",
              on ? "bg-danger text-sheet" : "bg-ink text-gold-bright",
            )}
          >
            {live.status === "listening" && <span aria-hidden className="absolute inset-0 animate-ping rounded-full bg-danger/25" />}
            {on ? <PauseIcon size={24} weight="fill" /> : <MicrophoneIcon size={26} weight="fill" />}
          </button>
          <p aria-live="polite" className="min-w-0 flex-1 text-[14px] leading-snug text-ink-soft">
            {statusText(live.status, demo, c.transcript.length > 0)}
          </p>
          <Button big variant={on ? "outline" : "ink"} disabled={leaving || c.transcript.length === 0} onClick={finish}>
            {leaving ? "Enregistrement…" : "Terminer"}
          </Button>
        </div>
      </div>
    </div>
  );
}

function statusText(s: string, demo: boolean, started: boolean) {
  if (s === "connecting") return demo ? "Connexion à l'avocat…" : "Connexion…";
  if (s === "listening") return demo ? "En conversation. Répondez à voix haute." : "Dirham écoute et remplit le dossier.";
  if (s === "ending") return "Derniers mots enregistrés…";
  if (s === "error") return "L'écoute n'a pas démarré.";
  if (started) return "En pause. Tout est enregistré : complétez à la main ou reprenez l'écoute.";
  return demo ? "Touchez le micro : l'avocat ouvre l'entretien." : "Touchez le micro pour écouter l'entretien.";
}

function LiveBadge({ status, reading, seconds }: { status: string; reading: boolean; seconds: number }) {
  const on = status === "listening";
  return (
    <div className="flex shrink-0 flex-col items-end gap-1">
      <span className={cx("flex items-center gap-2 rounded-full px-3 py-1 text-[13px] font-medium tabular-nums", on ? "bg-danger/10 text-danger" : "bg-line/70 text-ink-soft")}>
        <span className={cx("size-2 rounded-full", on ? "animate-pulse bg-danger" : "bg-ink-soft/50")} aria-hidden />
        {on ? "En direct" : "Pause"} · {clock(seconds)}
      </span>
      <span className={cx("flex items-center gap-1 text-[12px] text-gold transition-opacity", reading ? "opacity-100" : "opacity-0")}>
        <SparkleIcon size={12} weight="fill" /> lecture…
      </span>
    </div>
  );
}

// ------------------------------------------------------------ conversation

type Live = ReturnType<typeof useLiveInterview>;

function Conversation({ c, demo, live }: { c: LegalCase; demo: boolean; live: Live }) {
  const box = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    if (box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [c.transcript.length, live.partial]);
  const next = demo ? SCRIPT[live.scriptAt] : undefined;
  const clientName = c.fields.client_name || "Client";

  return (
    <section aria-label="Conversation" className="flex min-h-0 flex-col rounded-3xl border border-line bg-sheet lg:sticky lg:top-4 lg:h-[calc(100dvh-11rem)]">
      {demo ? (
        <div className="flex items-center justify-between gap-3 border-b border-line px-5 py-4">
          <Person initials="MA" name="Maître Amin" role="Avocat · agent vocal" active={live.speaking} dark />
          <span className="h-px flex-1 bg-line" aria-hidden />
          <Person initials={initials(clientName)} name={clientName} role="Client · vous" active={live.status === "listening" && !live.speaking} />
        </div>
      ) : (
        <div className="flex items-center gap-2 border-b border-line px-5 py-3.5 text-[14px] font-medium text-ink-soft">
          <ChatCircleDotsIcon size={18} /> Transcription
        </div>
      )}

      <div ref={box} className="flex max-h-[42dvh] min-h-40 flex-1 flex-col gap-3 overflow-y-auto px-5 py-4 lg:max-h-none">
        {c.transcript.length === 0 && !live.partial && (
          <p className="m-auto max-w-64 text-center text-[15px] leading-relaxed text-ink-soft">
            {demo ? "L'avocat parlera en premier. Votre réplique s'affiche sous la conversation." : "Les phrases de l'entretien s'afficheront ici, au fil de la conversation."}
          </p>
        )}
        {c.transcript.map((l, i) =>
          demo && l.speaker ? (
            <Bubble key={i} lawyer={l.speaker === "lawyer"} text={l.text} />
          ) : (
            <p key={i} dir="auto" className="animate-[rise_.35s_ease-out] font-serif text-[18px] leading-8">{l.text}</p>
          ),
        )}
        {live.partial && <p dir="auto" className="font-serif text-[18px] leading-8 text-ink-soft/70">{live.partial}</p>}
      </div>

      {next && live.status !== "idle" && (
        <div className="border-t border-dashed border-line px-5 py-3">
          <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-soft">Votre réplique</p>
          <p dir="rtl" lang="ar" className="mt-1 text-[20px] leading-9 text-ink-soft">{next.text}</p>
        </div>
      )}
    </section>
  );
}

const initials = (n: string) => n.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase() || "C";

function Person({ initials, name, role, active, dark }: { initials: string; name: string; role: string; active: boolean; dark?: boolean }) {
  return (
    <div className={cx("flex items-center gap-3", !dark && "flex-row-reverse text-end")}>
      <span
        className={cx(
          "relative flex size-12 shrink-0 items-center justify-center rounded-full font-serif text-[17px] font-semibold transition-shadow duration-300",
          dark ? "bg-ink text-gold-bright" : "bg-k-date-bg text-k-date",
          active && "shadow-[0_0_0_3px_var(--color-paper),0_0_0_5px_var(--color-gold-bright)]",
        )}
      >
        {initials}
        {active && <span aria-hidden className="absolute -inset-1 animate-ping rounded-full border border-gold-bright/60" />}
      </span>
      <div className="min-w-0">
        <p dir="auto" className="truncate text-[15px] font-semibold">{name}</p>
        <p className="text-[12px] text-ink-soft">{active ? (dark ? "parle…" : "à vous") : role}</p>
      </div>
    </div>
  );
}

function Bubble({ lawyer, text }: { lawyer: boolean; text: string }) {
  return (
    <div className={cx("flex animate-[rise_.35s_ease-out]", lawyer ? "justify-start" : "justify-end")}>
      <p
        dir="auto"
        className={cx(
          "max-w-[85%] rounded-3xl px-4 py-2.5 text-[18px] leading-8",
          lawyer ? "rounded-ss-md bg-ink text-paper" : "rounded-se-md border border-line bg-paper",
        )}
      >
        {text}
      </p>
    </div>
  );
}

// ------------------------------------------------------------ suggestions

function Suggestions({ c }: { c: LegalCase }) {
  const asked = new Set(c.asked_fields);
  // The template's questions for required facts still missing, three at a time.
  const template = c.to_ask.filter((t) => t.required).slice(0, 3);
  const ai = c.live_questions;
  if (!template.length && !ai.length) return null;
  return (
    <section aria-label="Questions à poser">
      <h2 className="mb-2 flex items-center gap-2 text-[14px] font-medium text-ink-soft">
        À demander au client
      </h2>
      <ul className="flex flex-col gap-1.5">
        {ai.map((q) => (
          <Question key={q.id} text={q.question} status={q.status} ai />
        ))}
        {template.map((t) => (
          <Question key={t.key} text={t.question} status={asked.has(t.key) ? "asked" : "open"} />
        ))}
      </ul>
    </section>
  );
}

function Question({ text, status, ai }: { text: string; status: "open" | "asked" | "answered"; ai?: boolean }) {
  return (
    <li
      className={cx(
        "flex animate-[rise_.35s_ease-out] items-start gap-3 rounded-2xl border px-4 py-3 transition-colors duration-500",
        status === "answered" ? "border-transparent bg-k-amount-bg/60" : status === "asked" ? "border-gold-bright bg-sheet" : "border-line bg-sheet",
      )}
    >
      <span
        className={cx(
          "mt-1 flex size-5 shrink-0 items-center justify-center rounded-full border",
          status === "answered" ? "border-k-amount bg-k-amount text-sheet" : status === "asked" ? "border-gold-bright" : "border-ink/25",
        )}
        aria-hidden
      >
        {status === "answered" ? <CheckIcon size={12} weight="bold" /> : status === "asked" && <span className="size-2 animate-pulse rounded-full bg-gold-bright" />}
      </span>
      <p className={cx("flex-1 text-[15px] leading-snug", status === "answered" && "text-ink-soft line-through decoration-ink-soft/40")}>{text}</p>
      <span className="flex shrink-0 items-center gap-1.5">
        {status === "asked" && <span className="text-[12px] font-medium text-gold">posée</span>}
        {ai && (
          <span className="flex items-center gap-1 rounded-full bg-ink px-2 py-0.5 text-[11px] font-semibold text-gold-bright">
            <SparkleIcon size={10} weight="fill" /> IA
          </span>
        )}
      </span>
    </li>
  );
}

// ------------------------------------------------------------ case type

function CaseTypePicker({ c, types, proposed, disabled }: { c: LegalCase; types: CaseType[]; proposed: string | null; disabled: boolean }) {
  const qc = useQueryClient();
  const [busy, setBusy] = useState(false);
  const set = async (slug: string) => {
    setBusy(true);
    try {
      qc.setQueryData(["case", c.id], await api.update(c.id, { case_type: slug }));
    } finally {
      setBusy(false);
    }
  };
  const p = types.find((t) => t.slug === proposed);
  if (c.case_type) return null;
  return (
    <section aria-label="Nature de l'affaire" className="flex flex-col gap-2">
      {p && (
        <div className="flex animate-[rise_.35s_ease-out] items-center gap-3 rounded-2xl bg-ink px-4 py-3 text-paper">
          <SparkleIcon size={18} weight="fill" className="shrink-0 text-gold-bright" />
          <p className="flex-1 text-[15px]">
            Affaire de <span className="font-semibold">{p.label.toLowerCase()}</span>, d'après la conversation.
          </p>
          <Button variant="gold" disabled={busy || disabled} onClick={() => set(p.slug)}>Confirmer</Button>
        </div>
      )}
      <div className="flex flex-wrap gap-1.5">
        {types.map((t) => (
          <button
            key={t.slug}
            disabled={busy || disabled}
            onClick={() => set(t.slug)}
            className={cx("h-9 rounded-full border px-3.5 text-[14px] disabled:opacity-50", t.slug === proposed ? "border-gold-bright bg-sheet font-medium" : "border-line bg-sheet text-ink-soft")}
          >
            {t.label}
          </button>
        ))}
      </div>
    </section>
  );
}

// ------------------------------------------------------------ form

function Form({ c, types, type, disabled }: { c: LegalCase; types: CaseType[]; type: CaseType | null; disabled: boolean }) {
  const common = useMemo(() => types[0]?.fields.filter((f) => types.every((t) => t.fields.some((x) => x.key === f.key))) ?? [], [types]);
  const fields = type?.fields ?? common;
  const filled = fields.filter((f) => (c.fields[f.key] ?? "").trim()).length;
  return (
    <section aria-label="Dossier">
      <h2 className="mb-2 flex items-baseline justify-between text-[14px] font-medium text-ink-soft">
        <span>Dossier du client</span>
        <span className="tabular-nums">{filled}/{fields.length} remplis</span>
      </h2>
      <div className="h-1 overflow-hidden rounded-full bg-line" aria-hidden>
        <div className="h-full rounded-full bg-gold-bright transition-[width] duration-700" style={{ width: `${(filled / Math.max(fields.length, 1)) * 100}%` }} />
      </div>
      <div className="mt-3 grid gap-2 sm:grid-cols-2">
        {fields.map((f) => (
          <Field key={f.key} c={c} f={f} disabled={disabled} />
        ))}
      </div>
    </section>
  );
}

function Field({ c, f, disabled }: { c: LegalCase; f: CaseField; disabled: boolean }) {
  const qc = useQueryClient();
  const server = c.fields[f.key] ?? "";
  const [v, setV] = useState(server);
  const [focused, setFocused] = useState(false);
  const [flash, setFlash] = useState(false);
  const prev = useRef(server);
  const ai = c.field_sources[f.key] === "ai" && !!server;

  useEffect(() => {
    if (focused || server === prev.current) return;
    prev.current = server;
    setV(server);
    if (server) {
      setFlash(true);
      const t = setTimeout(() => setFlash(false), 1600);
      return () => clearTimeout(t);
    }
  }, [server, focused]);

  async function save() {
    setFocused(false);
    if (v === server) return;
    prev.current = v;
    const u = await api.update(c.id, { fields: { ...c.fields, [f.key]: v } }).catch(() => null);
    if (u) qc.setQueryData(["case", u.id], u);
  }

  const long = f.type === "textarea";
  const input = "w-full bg-transparent text-[16px] outline-none placeholder:text-ink-soft/50";
  return (
    <label
      className={cx(
        "flex flex-col gap-1 rounded-2xl border px-4 py-3 transition-[background-color,border-color] duration-700",
        long && "sm:col-span-2",
        flash ? "border-gold-bright bg-k-date-bg" : server ? "border-line bg-sheet" : "border-dashed border-ink/15 bg-transparent",
        "focus-within:border-gold",
      )}
    >
      <span className="flex items-center gap-2 text-[12px] font-medium text-ink-soft">
        <span className="flex-1 truncate">
          {f.label}
          {f.required && <span className="text-gold"> *</span>}
        </span>
        {ai && (
          <span title={c.field_quotes[f.key] ? `« ${c.field_quotes[f.key]} »` : undefined} className="flex items-center gap-1 text-gold">
            <SparkleIcon size={11} weight="fill" /> entendu
          </span>
        )}
      </span>
      {long ? (
        <textarea dir="auto" rows={3} value={v} disabled={disabled} placeholder="—" onFocus={() => setFocused(true)} onChange={(e) => setV(e.target.value)} onBlur={save} className={cx(input, "resize-none leading-relaxed")} />
      ) : (
        <input dir="auto" value={v} disabled={disabled} placeholder="—" onFocus={() => setFocused(true)} onChange={(e) => setV(e.target.value)} onBlur={save} className={cx(input, "h-7 font-medium")} />
      )}
    </label>
  );
}

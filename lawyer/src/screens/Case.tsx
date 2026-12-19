import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CaretDownIcon, CheckCircleIcon, MicrophoneIcon, SparkleIcon, WarningIcon, XIcon } from "@phosphor-icons/react";
import { api, errorText, type CaseType, type Highlight, type LegalCase } from "../api";
import { navigate, type Step } from "../router";
import { BottomBar, Button, Card, Failure, Header, KINDS, Pill, Skeleton, cx } from "../ui";
import { CaseState, useCatalog } from "./Cases";

const STEPS: { id: Step; label: string }[] = [
  { id: "notes", label: "Points clés" },
  { id: "facts", label: "Faits" },
  { id: "open", label: "Dossier" },
];

function useCase(id: string) {
  return useQuery({
    queryKey: ["case", id],
    queryFn: () => api.case(id),
    // Polls while the notes are read, so the highlights appear on their own.
    refetchInterval: (q) => (q.state.data?.analysis.status === "running" ? 1500 : false),
  });
}

function useSave(id: string) {
  const qc = useQueryClient();
  return (c: LegalCase) => {
    qc.setQueryData(["case", id], c);
    qc.invalidateQueries({ queryKey: ["cases"] });
    qc.invalidateQueries({ queryKey: ["preview", id] });
  };
}

export function CaseScreen({ id, step }: { id: string; step: Step }) {
  const q = useCase(id);
  const catalog = useCatalog();
  const go = (s: Step) => navigate(`/cases/${id}?step=${s}`, true);

  if (q.isPending || catalog.isPending) return (<><Header title="Dossier" back="/" /><Skeleton h={160} n={2} /></>);
  if (q.isError || catalog.isError) {
    return (
      <>
        <Header title="Dossier" back="/" />
        <Failure text={`Le dossier n'a pas pu être chargé. ${errorText(q.error ?? catalog.error)}`} retry={() => (q.refetch(), catalog.refetch())} />
      </>
    );
  }
  const c = q.data;
  const types = catalog.data.case_types;
  const type = types.find((t) => t.slug === c.case_type) ?? null;

  return (
    <>
      <Header
        title={c.client_name}
        back="/"
        right={
          c.status !== "opened" && (
            <Button variant="outline" onClick={() => navigate(`/cases/${id}/live${c.client_name.endsWith("· démo") ? "?demo=1" : ""}`)}>
              <MicrophoneIcon size={18} weight="fill" className="text-gold" /> Entretien
            </Button>
          )
        }
        sub={
          <span className="flex items-center gap-2">
            <CaseState c={c} />
            <span className="truncate">{type?.label ?? "Nature à préciser"}</span>
          </span>
        }
      />
      <nav aria-label="Étapes" className="mb-5 grid grid-cols-3 gap-1 rounded-2xl bg-line/60 p-1">
        {STEPS.map((s, i) => (
          <button
            key={s.id}
            onClick={() => go(s.id)}
            aria-current={step === s.id ? "step" : undefined}
            className={cx("h-11 rounded-xl text-[14px] font-medium", step === s.id ? "bg-sheet shadow-sm" : "text-ink-soft")}
          >
            <span className="tabular-nums text-gold">{i + 1}</span> {s.label}
          </button>
        ))}
      </nav>

      <div className="pb-40">
        {step === "notes" && <NotesStep c={c} types={types} next={() => go("facts")} />}
        {step === "facts" && <FactsStep c={c} types={types} type={type} next={() => go("open")} />}
        {step === "open" && <OpenStep c={c} back={() => go("facts")} />}
      </div>
    </>
  );
}

// ------------------------------------------------------------- 1. notes

function NotesStep({ c, types, next }: { c: LegalCase; types: CaseType[]; next: () => void }) {
  const save = useSave(c.id);
  const qc = useQueryClient();
  const [sel, setSel] = useState<number | null>(null);
  const analyze = useMutation({
    mutationFn: () => api.analyze(c.id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["case", c.id] }),
  });
  const remove = useMutation({
    mutationFn: (i: number) => api.update(c.id, { highlights: c.highlights.filter((_, j) => j !== i) }),
    onSuccess: (u) => (save(u), setSel(null)),
  });
  const labels = useMemo(() => new Map(types.flatMap((t) => t.fields.map((f) => [f.key, f.label] as const))), [types]);
  useEffect(() => setSel(null), [c.highlights.length]);

  const a = c.analysis;
  const running = a.status === "running";
  const h = sel !== null ? c.highlights[sel] : null;
  const counts = Object.entries(c.highlights.reduce<Record<string, number>>((m, x) => ((m[x.kind] = (m[x.kind] ?? 0) + 1), m), {}));

  return (
    <section className="flex flex-col gap-3">
      {c.status !== "opened" &&
        (running ? (
          <Card className="flex items-center gap-3 p-4 text-[15px]">
            <span className="size-2.5 animate-pulse rounded-full bg-gold" aria-hidden />
            <span role="status">
              {a.stage === "transcribing" ? "Transcription de l'enregistrement…" : "Dirham remplit les documents…"}
            </span>
          </Card>
        ) : a.status === "failed" ? (
          <Card className="flex flex-col gap-2 border-k-claim/30 bg-k-claim-bg p-4 text-k-claim">
            <p className="flex items-center gap-2 font-medium" role="alert">
              <WarningIcon size={18} /> La lecture a échoué. Rien n'a été surligné.
            </p>
            {a.error && <p className="text-[14px]">{a.error}</p>}
            <Button variant="outline" className="self-start" disabled={analyze.isPending} onClick={() => analyze.mutate()}>
              Relancer
            </Button>
          </Card>
        ) : a.status === "done" ? (
          <p className="flex items-center gap-2 text-[15px]">
            <CheckCircleIcon size={18} weight="fill" className="text-gold" />
            <span>
              <span className="tabular-nums">{c.highlights.length}</span> points relevés
              {a.dropped > 0 && <span className="text-ink-soft"> · {a.dropped} écarté(s), introuvables dans les notes</span>}
            </span>
          </p>
        ) : c.transcript.length && !c.intake_text.trim() ? null : (
          <Button variant="gold" big disabled={!c.intake_text.trim() || analyze.isPending} onClick={() => analyze.mutate()}>
            <SparkleIcon size={20} weight="fill" /> Relever les points clés
          </Button>
        ))}
      {analyze.isError && <p role="alert" className="text-[14px] text-danger">{errorText(analyze.error)}</p>}

      {counts.length > 0 && (
        <ul aria-label="Légende" className="flex flex-wrap gap-1.5">
          {counts.map(([k, n]) => (
            <li key={k}>
              <Pill className={KINDS[k as Highlight["kind"]].cls}>
                {KINDS[k as Highlight["kind"]].label} <span className="ms-1 tabular-nums">{n}</span>
              </Pill>
            </li>
          ))}
        </ul>
      )}

      <Card className={cx("p-5", running && "opacity-60")}>
        {c.intake_text.trim() ? (
          <Notes text={c.intake_text} highlights={c.highlights} sel={sel} onSel={setSel} />
        ) : c.transcript.length ? (
          <ol className="flex flex-col gap-2">
            {c.transcript.map((l, i) => (
              <li key={i} dir="auto" className="font-serif text-[18px] leading-8">
                {l.speaker && <span className="me-2 font-sans text-[12px] font-semibold uppercase tracking-wider text-ink-soft">{l.speaker === "lawyer" ? "Avocat" : "Client"}</span>}
                {l.text}
              </li>
            ))}
          </ol>
        ) : (
          <p className="text-ink-soft">Aucune note.</p>
        )}
      </Card>

      {h && (
        <div className="fixed inset-x-0 bottom-0 z-30 rounded-t-[28px] border-t border-line bg-sheet shadow-[0_-12px_32px_rgba(21,24,30,0.12)]">
          <div className="mx-auto max-w-lg px-5 pb-[max(env(safe-area-inset-bottom),20px)] pt-4" role="dialog" aria-label="Point sélectionné">
            <div className="flex items-start gap-3">
              <Pill className={KINDS[h.kind].cls}>{KINDS[h.kind].label}</Pill>
              <div className="min-w-0 flex-1">
                <p dir="auto" className="text-[18px] font-semibold">{h.value}</p>
                <p className="text-[14px] text-ink-soft">{h.field ? `Remplit « ${labels.get(h.field) ?? h.field} »` : "À garder en tête"}</p>
              </div>
              <button aria-label="Fermer" onClick={() => setSel(null)} className="-me-2 flex size-11 items-center justify-center rounded-full active:bg-line/60">
                <XIcon size={20} />
              </button>
            </div>
            {c.status !== "opened" && (
              <Button variant="outline" className="mt-4 w-full" disabled={remove.isPending} onClick={() => remove.mutate(sel!)}>
                Retirer ce point
              </Button>
            )}
          </div>
        </div>
      )}

      {!h && (
        <BottomBar>
          <Button big className="flex-1" onClick={next} disabled={running}>
            Vérifier les faits
          </Button>
        </BottomBar>
      )}
    </section>
  );
}

function Notes({ text, highlights, sel, onSel }: { text: string; highlights: Highlight[]; sel: number | null; onSel: (i: number | null) => void }) {
  const parts: { t: string; i: number | null }[] = [];
  let at = 0;
  highlights.forEach((h, i) => {
    if (h.start < at || h.end > text.length) return;
    if (h.start > at) parts.push({ t: text.slice(at, h.start), i: null });
    parts.push({ t: text.slice(h.start, h.end), i });
    at = h.end;
  });
  if (at < text.length) parts.push({ t: text.slice(at), i: null });

  return (
    <p dir="auto" className="whitespace-pre-wrap font-serif text-[19px] leading-[1.9]">
      {parts.map((p, k) =>
        p.i === null ? (
          <span key={k}>{p.t}</span>
        ) : (
          <mark
            key={k}
            role="button"
            tabIndex={0}
            aria-pressed={sel === p.i}
            aria-label={`${KINDS[highlights[p.i].kind].label} : ${p.t}`}
            onClick={() => onSel(sel === p.i ? null : p.i)}
            onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), onSel(sel === p.i ? null : p.i))}
            className={cx(
              "cursor-pointer rounded-md px-0.5 py-0.5 box-decoration-clone",
              KINDS[highlights[p.i].kind].cls,
              sel === p.i && "outline-2 outline-offset-1 outline-ink",
            )}
          >
            {p.t}
          </mark>
        ),
      )}
    </p>
  );
}

// ------------------------------------------------------------- 2. facts

function FactsStep({ c, types, type, next }: { c: LegalCase; types: CaseType[]; type: CaseType | null; next: () => void }) {
  const save = useSave(c.id);
  const [values, setValues] = useState(c.fields);
  const [client, setClient] = useState(c.client_name);
  useEffect(() => setValues(c.fields), [c.fields]);
  const opened = c.status === "opened";
  const setType = useMutation({ mutationFn: (slug: string) => api.update(c.id, { case_type: slug }), onSuccess: save });
  const saveFacts = useMutation({ mutationFn: () => api.update(c.id, { client_name: client.trim(), fields: values }), onSuccess: save });

  const common = types[0]?.fields.filter((f) => types.every((t) => t.fields.some((x) => x.key === f.key))) ?? [];
  const fields = (type?.fields ?? common).filter((f) => f.key !== "client_name");
  const fromNotes = new Set(c.highlights.map((h) => h.field));
  const ask = [{ key: "client_name", label: "Client", question: "Quel est le nom complet du client ?", required: true }, ...fields]
    .filter((f) => !(f.key === "client_name" ? client : values[f.key] ?? "").trim())
    .sort((a, b) => Number(b.required) - Number(a.required));
  const dirty = client !== c.client_name || JSON.stringify(values) !== JSON.stringify(c.fields);

  return (
    <section className="flex flex-col gap-5">
      <div>
        <h2 className="mb-2 text-[14px] font-medium text-ink-soft">Nature de l'affaire</h2>
        <div className="grid grid-cols-2 gap-2">
          {types.map((t) => (
            <button
              key={t.slug}
              disabled={opened || setType.isPending}
              aria-pressed={c.case_type === t.slug}
              onClick={() => setType.mutate(t.slug)}
              className={cx(
                "flex min-h-16 flex-col items-start justify-center rounded-2xl border px-4 py-2 text-start disabled:opacity-60",
                c.case_type === t.slug ? "border-ink bg-ink text-paper" : "border-line bg-sheet",
              )}
            >
              <span className="text-[15px] font-semibold">{t.label}</span>
              <span dir="rtl" lang="ar" className={cx("text-[13px]", c.case_type === t.slug ? "text-paper/70" : "text-ink-soft")}>
                {t.label_ar}
              </span>
              {c.analysis.suggested_case_type === t.slug && c.case_type !== t.slug && (
                <span className="mt-1 text-[12px] font-medium text-gold">Proposé d'après les notes</span>
              )}
            </button>
          ))}
        </div>
        {type?.prerequisite && (
          <p className="mt-3 rounded-2xl bg-k-date-bg p-4 text-[14px] leading-relaxed text-k-date">
            <span className="font-semibold">Avant le tribunal — </span>
            {type.prerequisite}
          </p>
        )}
      </div>

      {type && ask.length > 0 && !opened && (
        <Card className="p-5">
          <h2 className="text-[16px] font-semibold">
            À demander au client <span className="tabular-nums text-ink-soft">({ask.length})</span>
          </h2>
          <p className="mt-0.5 text-[13px] text-ink-soft">Ce que les documents attendent et que l'entretien n'a pas dit.</p>
          <ol className="mt-3 flex flex-col">
            {ask.map((f) => (
              <li key={f.key}>
                <button
                  onClick={() => document.getElementById(`f-${f.key}`)?.focus()}
                  className="flex w-full items-start gap-3 border-t border-line py-3 text-start first:border-t-0"
                >
                  <span className={cx("mt-2 size-1.5 shrink-0 rounded-full", f.required ? "bg-danger" : "bg-gold")} aria-hidden />
                  <span className="flex-1 text-[15px] leading-snug">
                    {f.question}
                    {f.required && <span className="ms-1 text-[12px] font-medium text-danger">requis</span>}
                  </span>
                </button>
              </li>
            ))}
          </ol>
        </Card>
      )}

      <Card className="flex flex-col gap-4 p-5">
        <Field id="client_name" label="Client" ar="الموكل" required value={client} onChange={setClient} fromNotes={fromNotes.has("client_name")} disabled={opened} />
        {fields.map((f) => (
          <Field
            key={f.key}
            id={f.key}
            placeholder={f.question}
            type={f.type}
            label={f.label}
            ar={f.label_ar}
            required={f.required}
            long={f.kind === "fact" || f.kind === "claim"}
            value={values[f.key] ?? ""}
            fromNotes={fromNotes.has(f.key)}
            disabled={opened}
            onChange={(v) => setValues((s) => ({ ...s, [f.key]: v }))}
          />
        ))}
        {!type && <p className="text-[14px] text-ink-soft">Choisissez la nature de l'affaire pour voir les faits qui lui sont propres.</p>}
      </Card>
      {saveFacts.isError && <p role="alert" className="text-[14px] text-danger">{errorText(saveFacts.error)}</p>}

      <BottomBar>
        <Button
          big
          className="flex-1"
          disabled={saveFacts.isPending}
          onClick={() => (dirty && !opened ? saveFacts.mutate(undefined, { onSuccess: next }) : next())}
        >
          {saveFacts.isPending ? "Enregistrement…" : "Préparer le dossier"}
        </Button>
      </BottomBar>
    </section>
  );
}

function Field(p: {
  id: string;
  placeholder?: string;
  type?: string;
  label: string;
  ar: string;
  value: string;
  onChange: (v: string) => void;
  required?: boolean;
  long?: boolean;
  fromNotes?: boolean;
  disabled?: boolean;
}) {
  const cls = "w-full rounded-2xl border border-line bg-paper/60 px-4 text-[17px] outline-none focus:border-gold disabled:opacity-70";
  return (
    <label className="flex flex-col gap-1.5">
      <span className="flex items-baseline gap-2 text-[14px] font-medium">
        <span>
          {p.label}
          {p.required && <span className="text-gold"> *</span>}
        </span>
        <span dir="rtl" lang="ar" className="text-[13px] font-normal text-ink-soft">{p.ar}</span>
        {p.fromNotes && p.value && <span className="ms-auto text-[12px] font-medium text-gold">des notes</span>}
      </span>
      {p.long ? (
        <textarea id={`f-${p.id}`} placeholder={p.placeholder} dir="auto" rows={3} value={p.value} disabled={p.disabled} onChange={(e) => p.onChange(e.target.value)} className={cx(cls, "py-3 leading-7 placeholder:text-[15px] placeholder:text-ink-soft/60")} />
      ) : (
        <input
          id={`f-${p.id}`}
          placeholder={p.placeholder}
          type={p.type === "date" ? "date" : "text"}
          inputMode={p.type === "number" ? "numeric" : undefined}
          dir="auto"
          value={p.value} disabled={p.disabled} onChange={(e) => p.onChange(e.target.value)} className={cx(cls, "h-13 placeholder:text-[15px] placeholder:text-ink-soft/60")} />
      )}
    </label>
  );
}

// ------------------------------------------------------------- 3. open

function OpenStep({ c, back }: { c: LegalCase; back: () => void }) {
  const save = useSave(c.id);
  const preview = useQuery({ queryKey: ["preview", c.id], queryFn: () => api.preview(c.id) });
  const catalog = useCatalog();
  const open = useMutation({ mutationFn: () => api.open(c.id), onSuccess: (r) => save(r.case) });
  const labels = new Map<string, string>([["case_type", "Nature de l'affaire"]]);
  catalog.data?.case_types.forEach((t) => t.fields.forEach((f) => labels.set(f.key, f.label)));

  if (preview.isPending) return <Skeleton h={90} />;
  if (preview.isError) return <Failure text={`L'aperçu n'a pas pu être préparé. ${errorText(preview.error)}`} retry={() => preview.refetch()} />;
  const p = preview.data;
  const opened = c.status === "opened";
  const dash = import.meta.env.VITE_DIRHAM_WEB_URL || "http://localhost:3001";

  return (
    <section className="flex flex-col gap-5">
      {opened ? (
        <Card className="border-k-amount/30 bg-k-amount-bg p-5 text-k-amount">
          <p className="flex items-center gap-2 text-[16px] font-semibold">
            <CheckCircleIcon size={20} weight="fill" /> Dossier ouvert
          </p>
          <p className="mt-1 text-[15px]">Le chantier et ses {c.document_ids.length} documents sont dans Dirham.</p>
          {c.project_id && (
            <a href={`${dash}/projects/${c.project_id}`} className="mt-3 inline-flex h-11 items-center rounded-2xl bg-sheet px-4 text-[15px] font-medium text-ink">
              Voir dans Dirham
            </a>
          )}
        </Card>
      ) : p.missing_required.length > 0 ? (
        <Card className="bg-k-date-bg p-5 text-k-date">
          <p className="font-semibold">Il manque pour ouvrir le dossier :</p>
          <ul className="mt-2 list-disc ps-5 text-[15px]">
            {p.missing_required.map((k) => (
              <li key={k}>{p.to_ask.find((a) => a.key === k)?.question ?? labels.get(k) ?? k}</li>
            ))}
          </ul>
          <Button variant="outline" className="mt-3" onClick={back}>Compléter les faits</Button>
        </Card>
      ) : null}

      {p.deadlines.length > 0 && (
        <div>
          <h2 className="mb-2 text-[14px] font-medium text-ink-soft">Délais</h2>
          <div className="flex flex-col gap-2">
            {p.deadlines.map((d) => (
              <Card key={d.deadline_id} className="p-4">
                <div className="flex items-center gap-2">
                  <span className="flex-1 text-[16px] font-semibold">{d.label}</span>
                  {d.due_date ? (
                    <Pill className={(d.days_left ?? 0) < 0 ? "bg-k-claim-bg text-k-claim" : (d.days_left ?? 0) <= 15 ? "bg-k-date-bg text-k-date" : "bg-k-place-bg text-k-place"}>
                      <span className="tabular-nums">
                        {new Date(d.due_date).toLocaleDateString("fr-DZ", { day: "numeric", month: "short", year: "numeric" })}
                        {d.days_left !== null && (d.days_left < 0 ? " · dépassé" : ` · J-${d.days_left}`)}
                      </span>
                    </Pill>
                  ) : (
                    <span className="text-[13px] text-ink-soft">dès « {labels.get(d.from_field) ?? d.from_field} »</span>
                  )}
                </div>
                <p className="mt-1.5 text-[13px] leading-snug text-ink-soft">
                  {d.basis}
                  {!d.verified && <span className="ms-1 font-medium text-k-date">· à vérifier</span>}
                </p>
              </Card>
            ))}
          </div>
        </div>
      )}

      <div>
        <h2 className="mb-2 text-[14px] font-medium text-ink-soft">
          Documents préparés <span className="tabular-nums">({p.documents.length})</span>
        </h2>
        <div className="flex flex-col gap-2">
          {p.documents.map((d) => (
            <details key={d.template_id} className="group rounded-3xl border border-line bg-sheet">
              <summary className="flex cursor-pointer list-none items-center gap-3 p-4">
                <div className="min-w-0 flex-1">
                  <p className="text-[16px] font-semibold">{d.title}</p>
                  <p className={cx("text-[13px]", d.missing.length ? "text-k-date" : "text-k-amount")}>
                    {d.missing.length ? `${d.missing.length} information(s) à demander` : "Rempli"}
                  </p>
                </div>
                <CaretDownIcon size={16} className="text-ink-soft transition-transform group-open:rotate-180" />
              </summary>
              <div className="flex flex-col gap-3 border-t border-line px-5 pb-5 pt-4">
                {d.missing.length > 0 && (
                  <ul className="rounded-2xl bg-k-date-bg p-3 text-[14px] text-k-date">
                    {d.missing.map((k) => (
                      <li key={k}>· {p.to_ask.find((a) => a.key === k)?.question ?? labels.get(k) ?? k}</li>
                    ))}
                  </ul>
                )}
                {d.sections.map((s, i) => (
                  <div key={i}>
                    <p className="text-[12px] font-semibold uppercase tracking-wide text-ink-soft">{s.heading}</p>
                    <p dir="auto" className="mt-0.5 whitespace-pre-wrap font-serif text-[17px] leading-relaxed">
                      {s.text.split(/(\[à compléter : [^\]]+\])/g).map((part, j) =>
                        part.startsWith("[à compléter") ? (
                          <mark key={j} className="rounded bg-k-date-bg px-1 font-sans text-[14px] text-k-date">{part.slice(1, -1)}</mark>
                        ) : (
                          <span key={j}>{part}</span>
                        ),
                      )}
                    </p>
                  </div>
                ))}
              </div>
            </details>
          ))}
        </div>
      </div>
      {open.isError && <p role="alert" className="text-[14px] text-danger">{errorText(open.error)}</p>}

      {!opened && (
        <BottomBar>
          <div className="flex flex-1 flex-col gap-1.5">
            <Button big variant="gold" className="w-full" disabled={p.missing_required.length > 0 || open.isPending} onClick={() => open.mutate()}>
              {open.isPending ? "Ouverture…" : "Ouvrir le dossier"}
            </Button>
            <p className="text-center text-[13px] text-ink-soft">
              {p.missing_required.length ? "Complétez d'abord les faits requis." : "Crée le chantier et ses documents dans Dirham."}
            </p>
          </div>
        </BottomBar>
      )}
    </section>
  );
}

import { Fragment, type ReactNode } from "react";
import { CircleNotchIcon, ProhibitIcon } from "@phosphor-icons/react";
import type { ChatCitation } from "@/actions/chat";
import { langProps } from "@/components/contracts/law-citation";

// Same marker the backend checks (services/law_tools.py CITATION_RE):
// [[DZ-LOI-18-07-art-7]] or [[DZ-LOI-18-07-art-7: « quote »]], [[JO-118827]].
const MARKER = /\[\[\s*((?:DZ|JO)-[A-Za-z0-9-]+?)\s*(?::\s*([^\]]*?))?\s*\]\]/g;

function cleanQuote(raw?: string): string {
  return (raw ?? "").trim().replace(/^[«"“']+|[»"”']+$/g, "").trim();
}

interface Ctx {
  byMarker: Map<string, ChatCitation>;
  cardNumber: Map<string, number>;
  checking: boolean;
}

/** The assistant's answer: its light markdown (headings, bold, lists,
 * quotes, rules) as real formatting, and each citation marker replaced. A
 * verified one shows its quote and the number of its source card, an
 * unverified one is shown as removed (FR-LAW-11: never silently), and while
 * the answer streams a marker waits for the check. */
export function CitationText({
  text,
  citations,
  checking,
}: {
  text: string;
  citations?: ChatCitation[];
  checking: boolean;
}) {
  const ctx: Ctx = { byMarker: new Map((citations ?? []).map((c) => [c.marker, c])), cardNumber: new Map(), checking };
  for (const c of citations ?? []) {
    if (c.verified && !ctx.cardNumber.has(c.id)) ctx.cardNumber.set(c.id, ctx.cardNumber.size + 1);
  }
  return <div className="space-y-2 text-sm leading-relaxed">{blocks(text, ctx)}</div>;
}

function blocks(text: string, ctx: Ctx): ReactNode[] {
  const lines = text.replace(/\r\n/g, "\n").split("\n");
  const out: ReactNode[] = [];
  let i = 0;
  const take = (re: RegExp) => {
    const items: string[] = [];
    while (i < lines.length && re.test(lines[i])) items.push(lines[i++].replace(re, ""));
    return items;
  };
  while (i < lines.length) {
    const line = lines[i];
    const key = `b${i}`;
    if (!line.trim()) {
      i++;
    } else if (/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
      out.push(<hr key={key} className="border-border" />);
      i++;
    } else if (/^\s*#{1,6}\s+/.test(line)) {
      out.push(
        <p key={key} className="pt-1 font-semibold text-foreground" dir="auto">
          {inline(line.replace(/^\s*#{1,6}\s+/, ""), ctx, key)}
        </p>,
      );
      i++;
    } else if (/^\s*>\s?/.test(line)) {
      const items = take(/^\s*>\s?/);
      out.push(
        <blockquote key={key} className="border-s-2 border-primary/50 ps-3 text-foreground/85" dir="auto">
          {items.map((t, k) => (
            <p key={k}>{inline(t, ctx, `${key}-${k}`)}</p>
          ))}
        </blockquote>,
      );
    } else if (/^\s*[-*•]\s+/.test(line)) {
      const items = take(/^\s*[-*•]\s+/);
      out.push(
        <ul key={key} className="list-disc space-y-1 ps-5" dir="auto">
          {items.map((t, k) => (
            <li key={k}>{inline(t, ctx, `${key}-${k}`)}</li>
          ))}
        </ul>,
      );
    } else if (/^\s*\d+[.)]\s+/.test(line)) {
      const items = take(/^\s*\d+[.)]\s+/);
      out.push(
        <ol key={key} className="list-decimal space-y-1 ps-5" dir="auto">
          {items.map((t, k) => (
            <li key={k}>{inline(t, ctx, `${key}-${k}`)}</li>
          ))}
        </ol>,
      );
    } else {
      const para: string[] = [];
      while (i < lines.length && lines[i].trim() && !/^\s*(#{1,6}\s|>|[-*•]\s|\d+[.)]\s|-{3,}\s*$)/.test(lines[i])) para.push(lines[i++]);
      if (!para.length) para.push(lines[i++]);
      out.push(
        <p key={key} dir="auto">
          {para.map((t, k) => (
            <Fragment key={k}>
              {k > 0 && <br />}
              {inline(t, ctx, `${key}-${k}`)}
            </Fragment>
          ))}
        </p>,
      );
    }
  }
  return out;
}

function emphasis(text: string, key: string): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(/\*\*(.+?)\*\*|`([^`]+)`|(?<![\w*])\*(?!\s)([^*\n]+?)\*(?![\w*])/g)) {
    const at = m.index ?? 0;
    out.push(text.slice(last, at));
    out.push(
      m[1] !== undefined ? (
        <strong key={`${key}-${at}`} className="font-semibold text-foreground">
          {m[1]}
        </strong>
      ) : m[3] !== undefined ? (
        <em key={`${key}-${at}`}>{m[3]}</em>
      ) : (
        <code key={`${key}-${at}`} className="rounded bg-muted px-1 text-[0.85em]">
          {m[2]}
        </code>
      ),
    );
    last = at + m[0].length;
  }
  out.push(text.slice(last));
  return out;
}

function inline(text: string, ctx: Ctx, key: string): ReactNode[] {
  const parts: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(MARKER)) {
    const at = m.index ?? 0;
    parts.push(...emphasis(text.slice(last, at), `${key}-t${at}`));
    last = at + m[0].length;
    const c = ctx.byMarker.get(m[0]);
    const k = `${key}-m${at}`;
    if (!c) {
      parts.push(
        ctx.checking ? (
          <span key={k} className="inline-flex items-center gap-1 rounded bg-muted px-1.5 text-[11px] text-muted-foreground align-baseline">
            <CircleNotchIcon className="size-3 animate-spin" aria-hidden />
            checking citation
          </span>
        ) : (
          <RemovedChip key={k} reason="not checked" />
        ),
      );
      continue;
    }
    if (!c.verified) {
      parts.push(<RemovedChip key={k} reason={c.reason ?? "could not be verified"} />);
      continue;
    }
    const quote = cleanQuote(m[2]);
    const n = ctx.cardNumber.get(c.id);
    parts.push(
      <Fragment key={k}>
        {quote && (
          <span className="italic text-foreground/80" {...langProps(quote)}>
            « {quote} »
          </span>
        )}
        <a
          href={`#source-${n}`}
          className="ms-0.5 inline-flex items-center rounded bg-orange-500/10 px-1 text-[11px] font-semibold text-orange-700 no-underline align-super hover:bg-orange-500/20"
          aria-label={`Source ${n}`}
        >
          {n}
        </a>
      </Fragment>,
    );
  }
  parts.push(...emphasis(text.slice(last), `${key}-t${last}`));
  return parts;
}

function RemovedChip({ reason }: { reason: string }) {
  return (
    <span
      className="inline-flex items-center gap-1 rounded bg-destructive/10 px-1.5 text-[11px] font-medium text-destructive align-baseline"
      title={reason}
    >
      <ProhibitIcon className="size-3" aria-hidden />
      citation removed: could not be verified
    </span>
  );
}

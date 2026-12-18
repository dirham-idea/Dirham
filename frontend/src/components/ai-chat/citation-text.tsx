import { Fragment } from "react";
import { CircleNotchIcon, ProhibitIcon } from "@phosphor-icons/react";
import type { ChatCitation } from "@/actions/chat";
import { langProps } from "@/components/contracts/law-citation";

// Same marker the backend checks (services/law_tools.py CITATION_RE):
// [[DZ-LOI-18-07-art-7]] or [[DZ-LOI-18-07-art-7: « quote »]], [[JO-118827]].
const MARKER = /\[\[\s*((?:DZ|JO)-[A-Za-z0-9-]+?)\s*(?::\s*([^\]]*?))?\s*\]\]/g;

function cleanQuote(raw?: string): string {
  return (raw ?? "").trim().replace(/^[«"“']+|[»"”']+$/g, "").trim();
}

/** The answer text with each citation marker replaced: a verified one shows
 * its quote and the number of its source card, an unverified one is shown
 * as removed (FR-LAW-11: never silently), and while the answer streams a
 * marker waits for the check. */
export function CitationText({
  text,
  citations,
  checking,
}: {
  text: string;
  citations?: ChatCitation[];
  checking: boolean;
}) {
  const byMarker = new Map((citations ?? []).map((c) => [c.marker, c]));
  const cardNumber = new Map<string, number>();
  for (const c of citations ?? []) {
    if (c.verified && !cardNumber.has(c.id)) cardNumber.set(c.id, cardNumber.size + 1);
  }

  const parts: React.ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(MARKER)) {
    const at = m.index ?? 0;
    parts.push(text.slice(last, at));
    last = at + m[0].length;
    const c = byMarker.get(m[0]);
    if (!c) {
      parts.push(
        checking ? (
          <span key={at} className="inline-flex items-center gap-1 rounded bg-muted px-1.5 text-[11px] text-muted-foreground align-baseline">
            <CircleNotchIcon className="size-3 animate-spin" aria-hidden />
            checking citation
          </span>
        ) : (
          <RemovedChip key={at} reason="not checked" />
        ),
      );
      continue;
    }
    if (!c.verified) {
      parts.push(<RemovedChip key={at} reason={c.reason ?? "could not be verified"} />);
      continue;
    }
    const quote = cleanQuote(m[2]);
    parts.push(
      <Fragment key={at}>
        {quote && (
          <span className="italic text-foreground/80" {...langProps(quote)}>
            « {quote} »
          </span>
        )}
        <a
          href={`#source-${cardNumber.get(c.id)}`}
          className="ms-0.5 inline-flex items-center rounded bg-orange-500/10 px-1 text-[11px] font-semibold text-orange-700 no-underline align-super hover:bg-orange-500/20"
          aria-label={`Source ${cardNumber.get(c.id)}`}
        >
          {cardNumber.get(c.id)}
        </a>
      </Fragment>,
    );
  }
  parts.push(text.slice(last));
  return <>{parts}</>;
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

import { useId } from "react";
import { Link } from "@tanstack/react-router";
import {
  ArrowRightIcon,
  ClockCounterClockwiseIcon,
  SealCheckIcon,
  UserCheckIcon,
  WarningCircleIcon,
  WarningIcon,
} from "@phosphor-icons/react";
import { formatDistanceToNowStrict } from "date-fns";
import type { AttentionItem, AttentionReason } from "@/lib/contract-analytics";

const REASONS: Record<
  AttentionReason,
  { text: (item: AttentionItem) => string; icon: typeof WarningIcon; className: string }
> = {
  check_failed: {
    text: () => "Check failed: run it again",
    icon: WarningCircleIcon,
    className: "bg-red-500/10 text-red-700",
  },
  serious_findings: {
    text: (i) => `${i.serious} serious ${i.serious === 1 ? "finding" : "findings"}`,
    icon: WarningIcon,
    className: "bg-orange-500/10 text-orange-700",
  },
  not_checked: {
    text: () => "Not checked yet",
    icon: ClockCounterClockwiseIcon,
    className: "bg-muted text-muted-foreground",
  },
};

const SHOWN = 5;

interface Props {
  items: AttentionItem[];
  /** Contracts assigned to the user for sign-off: the API gives a count only. */
  toReview: number;
}

export function AttentionQueue({ items, toReview }: Props) {
  const uid = useId();
  const shown = items.slice(0, SHOWN);
  const rest = items.length - shown.length;
  const nothing = items.length === 0 && toReview === 0;

  return (
    <section aria-labelledby={`${uid}-title`} className="p-6 border rounded-xl shadow-island bg-card h-full">
      <div className="flex items-baseline justify-between gap-3">
        <h2 id={`${uid}-title`} className="text-lg font-semibold font-title">
          Needs attention
        </h2>
        {!nothing && (
          <span className="text-sm text-muted-foreground tabular-nums">
            {items.length + (toReview > 0 ? 1 : 0)} {items.length + (toReview > 0 ? 1 : 0) === 1 ? "item" : "items"}
          </span>
        )}
      </div>

      {nothing ? (
        <div className="mt-4 flex items-center gap-3 rounded-lg bg-muted/50 px-4 py-4 text-sm">
          <SealCheckIcon className="size-5 shrink-0 text-green-700" weight="bold" aria-hidden />
          <p>
            Nothing is waiting on you. Every open contract has been checked and has no serious findings.
          </p>
        </div>
      ) : (
        <ul className="mt-3 divide-y">
          {toReview > 0 && (
            <li>
              <Link
                to="/contracts"
                search={{ step: "pending" } as never}
                className="group flex items-center gap-3 rounded-md py-3 -mx-2 px-2 hover:bg-muted/50 focus-visible:outline-2 focus-visible:outline-orange-700"
              >
                <UserCheckIcon className="size-5 shrink-0 text-muted-foreground" aria-hidden />
                <span className="flex-1 text-sm font-medium">
                  {toReview === 1 ? "1 contract is" : `${toReview} contracts are`} waiting for your sign-off
                </span>
                <ArrowRightIcon className="size-4 text-muted-foreground group-hover:text-foreground rtl:rotate-180" aria-hidden />
              </Link>
            </li>
          )}
          {shown.map((item) => {
            const r = REASONS[item.reason];
            const Icon = r.icon;
            const when = item.contract.last_updated ?? item.contract.created_at;
            return (
              <li key={item.contract._id}>
                <Link
                  to="/contracts/$id"
                  params={{ id: item.contract._id }}
                  className="group flex items-center gap-3 rounded-md py-3 -mx-2 px-2 hover:bg-muted/50 focus-visible:outline-2 focus-visible:outline-orange-700"
                >
                  <span className="min-w-0 flex-1">
                    <span dir="auto" className="block truncate text-sm font-medium">
                      {item.contract.file_name}
                    </span>
                    <span className="block text-xs text-muted-foreground">
                      Updated {formatDistanceToNowStrict(new Date(when), { addSuffix: true })}
                    </span>
                  </span>
                  <span
                    className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ${r.className}`}
                  >
                    <Icon className="size-3.5" weight="bold" aria-hidden />
                    {r.text(item)}
                  </span>
                  <ArrowRightIcon className="size-4 shrink-0 text-muted-foreground group-hover:text-foreground rtl:rotate-180" aria-hidden />
                </Link>
              </li>
            );
          })}
        </ul>
      )}

      {rest > 0 && (
        <Link
          to="/contracts"
          search={{ step: "pending" } as never}
          className="mt-3 inline-block text-sm font-medium text-orange-700 hover:underline"
        >
          {rest} more open {rest === 1 ? "contract" : "contracts"}
        </Link>
      )}
    </section>
  );
}

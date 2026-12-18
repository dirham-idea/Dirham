import type { ButtonHTMLAttributes, ReactNode } from "react";
import { ArrowLeftIcon } from "@phosphor-icons/react";
import { navigate } from "./router";
import type { Kind } from "./api";

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

type Variant = "ink" | "outline" | "ghost" | "gold";

const VARIANTS: Record<Variant, string> = {
  ink: "bg-ink text-paper active:bg-ink/85",
  gold: "bg-gold text-sheet active:bg-gold/85",
  outline: "border border-ink/20 bg-sheet text-ink active:bg-line/60",
  ghost: "text-ink active:bg-line/60",
};

export function Button({
  variant = "ink",
  big,
  className,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; big?: boolean }) {
  return (
    <button
      {...props}
      className={cx(
        "inline-flex items-center justify-center gap-2 rounded-2xl font-medium transition-[background-color,transform] active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-40",
        big ? "h-14 px-6 text-[17px]" : "h-11 px-4 text-[15px]",
        VARIANTS[variant],
        className,
      )}
    />
  );
}

// Screen title in the serif: the one place the app sounds like a law office.
export function Header({ title, back, sub, right }: { title: string; back?: string; sub?: ReactNode; right?: ReactNode }) {
  return (
    <header className="flex items-start gap-1 pb-4 pt-2">
      {back && (
        <button
          onClick={() => (history.length > 1 ? history.back() : navigate(back))}
          aria-label="Retour"
          className="-ms-2 flex size-11 shrink-0 items-center justify-center rounded-full active:bg-line/60"
        >
          <ArrowLeftIcon size={22} />
        </button>
      )}
      <div className="min-w-0 flex-1 pt-1">
        <h1 dir="auto" className="truncate font-serif text-[28px] font-semibold leading-tight tracking-tight">
          {title}
        </h1>
        {sub && <div className="mt-1 text-[14px] text-ink-soft">{sub}</div>}
      </div>
      {right}
    </header>
  );
}

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={cx("rounded-3xl border border-line bg-sheet", className)}>{children}</div>;
}

export function Skeleton({ h = 72, n = 3 }: { h?: number; n?: number }) {
  return (
    <div className="flex flex-col gap-2" aria-busy aria-label="Chargement">
      {Array.from({ length: n }, (_, i) => (
        <div key={i} className="animate-pulse rounded-3xl bg-line/60" style={{ height: h }} />
      ))}
    </div>
  );
}

export function Failure({ text, retry }: { text: string; retry: () => void }) {
  return (
    <Card className="p-5">
      <p className="text-[15px]">{text}</p>
      <Button variant="outline" className="mt-3" onClick={retry}>
        Réessayer
      </Button>
    </Card>
  );
}

// The bar of actions pinned above the home indicator.
export function BottomBar({ children }: { children: ReactNode }) {
  return (
    <div className="fixed inset-x-0 bottom-0 z-20 border-t border-line bg-paper/95 backdrop-blur">
      <div className="mx-auto flex max-w-lg gap-2 px-5 pb-[max(env(safe-area-inset-bottom),16px)] pt-3">{children}</div>
    </div>
  );
}

export const KINDS: Record<Kind, { label: string; cls: string }> = {
  party: { label: "Partie", cls: "bg-k-party-bg text-k-party" },
  date: { label: "Date", cls: "bg-k-date-bg text-k-date" },
  amount: { label: "Montant", cls: "bg-k-amount-bg text-k-amount" },
  claim: { label: "Demande", cls: "bg-k-claim-bg text-k-claim font-medium" },
  place: { label: "Lieu", cls: "bg-k-place-bg text-k-place" },
  reference: { label: "Référence", cls: "bg-k-ref-bg text-k-ref" },
  fact: { label: "Fait", cls: "bg-transparent text-ink underline decoration-gold-bright decoration-2 underline-offset-4" },
};

export function Pill({ className, children }: { className?: string; children: ReactNode }) {
  return <span className={cx("inline-flex shrink-0 items-center rounded-full px-2.5 py-1 text-[12px] font-medium", className)}>{children}</span>;
}

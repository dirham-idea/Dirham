import { Link } from "@tanstack/react-router";

interface StatsCardProps {
  title: string;
  value: number;
  hint?: string;
  search?: { step?: string; treatment?: string };
}

/** A label and a figure; opens the contract list with the matching filter. */
export function StatsCard({ title, value, hint, search }: StatsCardProps) {
  return (
    <Link
      to="/contracts"
      search={search as never}
      className="block p-5 border rounded-xl shadow-island bg-card size-full transition-colors hover:border-primary/40 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
    >
      <p className="text-sm text-muted-foreground">{title}</p>
      <p className="text-2xl font-title font-semibold mt-1 tabular-nums">{value}</p>
      {hint && <p className="text-xs text-muted-foreground mt-1">{hint}</p>}
    </Link>
  );
}

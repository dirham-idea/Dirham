import type { HighlightKind } from "@/actions/legal-cases";

// One tinted pair per kind, from the status recipe (DESIGN.md: -500/10 tint,
// -700 text, AA on every tint). The kind is always written next to the color.
export const KIND_STYLE: Record<HighlightKind, { label: string; tint: string }> = {
  party: { label: "Partie", tint: "bg-blue-500/10 text-blue-700" },
  date: { label: "Date", tint: "bg-amber-500/10 text-amber-700" },
  amount: { label: "Montant", tint: "bg-green-500/10 text-green-700" },
  claim: { label: "Demande", tint: "bg-orange-500/15 font-medium text-orange-700" },
  // Facts are the commonest kind: an underline, so tinted kinds stay legible beside them.
  fact: { label: "Fait", tint: "bg-transparent text-foreground underline decoration-dotted decoration-2 underline-offset-4 decoration-foreground/50" },
  place: { label: "Lieu", tint: "bg-gray-500/10 text-gray-700" },
  reference: { label: "Référence", tint: "bg-muted text-foreground" },
};

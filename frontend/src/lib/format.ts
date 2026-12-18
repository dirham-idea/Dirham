// "data_privacy" -> "Data privacy": stored enum-like values shown as words.
export function humanize(value?: string | null): string {
  if (!value) return "";
  const s = value.replace(/_/g, " ").toLowerCase();
  return s.charAt(0).toUpperCase() + s.slice(1);
}

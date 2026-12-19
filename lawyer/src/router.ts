import { useSyncExternalStore } from "react";

// A handful of screens don't need a router library: the path is the state.
export type Route =
  | { name: "cases" }
  | { name: "new" }
  | { name: "case"; id: string; step: Step }
  | { name: "live"; id: string; demo: boolean }
  | { name: "login" };

export type Step = "notes" | "facts" | "open";

function parse(): Route {
  const { pathname, search } = window.location;
  if (pathname === "/login") return { name: "login" };
  if (pathname === "/new") return { name: "new" };
  const live = pathname.match(/^\/cases\/([a-f0-9]{24})\/live$/);
  if (live) return { name: "live", id: live[1], demo: new URLSearchParams(search).get("demo") === "1" };
  const m = pathname.match(/^\/cases\/([a-f0-9]{24})$/);
  if (m) {
    const s = new URLSearchParams(search).get("step");
    return { name: "case", id: m[1], step: s === "facts" || s === "open" ? s : "notes" };
  }
  return { name: "cases" };
}

let current = parse();
const listeners = new Set<() => void>();
window.addEventListener("popstate", () => {
  current = parse();
  listeners.forEach((l) => l());
});

export function navigate(to: string, replace = false) {
  if (replace) history.replaceState(null, "", to);
  else history.pushState(null, "", to);
  current = parse();
  listeners.forEach((l) => l());
  if (!replace) window.scrollTo(0, 0);
}

export function useRoute(): Route {
  return useSyncExternalStore(
    (l) => (listeners.add(l), () => listeners.delete(l)),
    () => current,
  );
}

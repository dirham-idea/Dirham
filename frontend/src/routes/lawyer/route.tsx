import { Link, Outlet, createFileRoute, redirect, useRouterState } from "@tanstack/react-router";
import { useEffect } from "react";
import { BriefcaseIcon, FolderSimpleIcon, MicrophoneIcon } from "@phosphor-icons/react";
import { currentUserQueryOptions } from "../(app)/route";
import { cn } from "@/lib/utils";

// Dirham Lawyer: the phone-first app a lawyer opens in the first meeting.
// Same login and API as the web app, its own shell and install manifest
// (index.html points /lawyer at lawyer.webmanifest).
export const Route = createFileRoute("/lawyer")({
  beforeLoad: async ({ context, location }) => {
    try {
      await context.queryClient.ensureQueryData(currentUserQueryOptions);
    } catch {
      throw redirect({ to: "/login", search: { redirect: location.href } });
    }
  },
  component: LawyerShell,
});

function useServiceWorker() {
  useEffect(() => {
    if (!("serviceWorker" in navigator) || import.meta.env.DEV) return;
    navigator.serviceWorker.register("/lawyer-sw.js", { scope: "/lawyer" }).catch(() => {
      /* the app works without it; only install and offline shell are lost */
    });
  }, []);
}

function LawyerShell() {
  useServiceWorker();
  const path = useRouterState({ select: (s) => s.location.pathname });

  return (
    <div className="min-h-dvh bg-background">
      <div className="mx-auto flex min-h-dvh max-w-md flex-col">
        <header className="sticky top-0 z-20 flex items-center gap-2 bg-background/90 px-4 pb-2 pt-[max(env(safe-area-inset-top),12px)] backdrop-blur">
          <Link to="/lawyer" className="flex items-center gap-2 rounded-full outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50">
            <img src="/logo-square.svg" alt="" className="size-6" />
            <span className="font-title text-base font-bold tracking-tight">Dirham</span>
            <span className="rounded-full bg-card px-2 py-0.5 text-xs font-medium text-muted-foreground">Avocat</span>
          </Link>
        </header>

        <main className="flex-1 px-4 pb-[calc(env(safe-area-inset-bottom)+96px)]">
          <Outlet />
        </main>

        <nav
          aria-label="Navigation"
          className="fixed inset-x-0 bottom-0 z-30 mx-auto max-w-md px-4 pb-[max(env(safe-area-inset-bottom),12px)]"
        >
          <div className="flex items-center justify-around rounded-full bg-card px-6 py-2 shadow-lg shadow-black/5">
            <TabLink to="/lawyer" active={path === "/lawyer" || path.startsWith("/lawyer/cases")} label="Dossiers">
              <FolderSimpleIcon className="size-6" />
            </TabLink>
            <Link
              to="/lawyer/new"
              aria-label="Nouvelle consultation"
              className={cn(
                "-mt-8 flex size-16 items-center justify-center rounded-full bg-primary text-primary-foreground shadow-lg shadow-primary/30 outline-none",
                "transition-transform active:scale-95 focus-visible:ring-[3px] focus-visible:ring-ring/50",
              )}
            >
              <MicrophoneIcon weight="fill" className="size-7" />
            </Link>
            <TabLink to="/projects" active={false} label="Chantiers">
              <BriefcaseIcon className="size-6" />
            </TabLink>
          </div>
        </nav>
      </div>
    </div>
  );
}

function TabLink({ to, active, label, children }: { to: "/lawyer" | "/projects"; active: boolean; label: string; children: React.ReactNode }) {
  return (
    <Link
      to={to}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex min-w-14 flex-col items-center gap-0.5 rounded-full px-3 py-1 text-xs font-medium outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50",
        active ? "text-foreground" : "text-muted-foreground",
      )}
    >
      {children}
      <span>{label}</span>
    </Link>
  );
}

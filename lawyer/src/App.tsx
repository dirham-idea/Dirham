import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import { navigate, useRoute } from "./router";
import { LoginScreen } from "./screens/Login";
import { CasesScreen } from "./screens/Cases";
import { NewCaseScreen } from "./screens/NewCase";
import { CaseScreen } from "./screens/Case";

export function App() {
  const route = useRoute();
  const me = useQuery({ queryKey: ["me"], queryFn: api.me, retry: false, staleTime: 60_000 });

  // Signed out: every screen but login sends you to login, and back after.
  useEffect(() => {
    if (me.isError && route.name !== "login") {
      navigate(`/login?next=${encodeURIComponent(location.pathname + location.search)}`, true);
    }
  }, [me.isError, route.name]);

  if (route.name === "login") return <LoginScreen />;
  if (me.isPending || me.isError) {
    return (
      <div className="flex min-h-dvh items-center justify-center">
        <img src="/icon.svg" alt="" className="size-14 animate-pulse rounded-2xl" />
      </div>
    );
  }
  return (
    <main className="mx-auto max-w-lg px-5 pt-[max(env(safe-area-inset-top),12px)]">
      {route.name === "cases" && <CasesScreen user={me.data} />}
      {route.name === "new" && <NewCaseScreen />}
      {route.name === "case" && <CaseScreen id={route.id} step={route.step} />}
    </main>
  );
}

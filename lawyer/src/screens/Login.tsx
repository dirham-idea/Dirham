import { useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, errorText } from "../api";
import { navigate } from "../router";
import { Button, cx } from "../ui";

export function LoginScreen() {
  const qc = useQueryClient();
  const [mode, setMode] = useState<"in" | "up">("in");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const user = mode === "in" ? await api.login(email, password) : await api.register(name, email, password);
      qc.setQueryData(["me"], user);
      const next = new URLSearchParams(location.search).get("next");
      navigate(next && next.startsWith("/") && !next.startsWith("//") ? next : "/", true);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  const input =
    "h-14 w-full rounded-2xl border border-line bg-sheet px-4 text-[17px] outline-none placeholder:text-ink-soft/70 focus:border-gold";

  return (
    <div className="flex min-h-dvh flex-col bg-ink text-paper">
      <div className="mx-auto flex w-full max-w-lg flex-1 flex-col justify-end px-6 pb-10 pt-[max(env(safe-area-inset-top),48px)]">
        <img src="/icon.svg" alt="" className="size-16 rounded-2xl ring-1 ring-paper/15" />
        <h1 className="mt-6 font-serif text-[40px] font-semibold leading-[1.05] tracking-tight">Dirham Avocat</h1>
        <p className="mt-3 max-w-xs text-[16px] leading-relaxed text-paper/70">
          Écoutez le client. Le dossier se prépare pendant l'entretien.
        </p>
        <p dir="rtl" lang="ar" className="mt-1 text-[16px] text-paper/50">
          استمع إلى موكلك، والملف يُحضَّر أثناء المقابلة.
        </p>
      </div>

      <div className="rounded-t-[32px] bg-paper text-ink">
        <form onSubmit={submit} className="mx-auto flex max-w-lg flex-col gap-3 px-6 pb-[max(env(safe-area-inset-bottom),24px)] pt-6">
          <div role="tablist" className="mb-2 grid grid-cols-2 rounded-2xl bg-line/60 p-1">
            {(["in", "up"] as const).map((m) => (
              <button
                key={m}
                type="button"
                role="tab"
                aria-selected={mode === m}
                onClick={() => (setMode(m), setError(null))}
                className={cx("h-11 rounded-xl text-[15px] font-medium", mode === m ? "bg-sheet shadow-sm" : "text-ink-soft")}
              >
                {m === "in" ? "Se connecter" : "Créer un compte"}
              </button>
            ))}
          </div>

          {mode === "up" && (
            <input className={input} value={name} onChange={(e) => setName(e.target.value)} placeholder="Nom complet (Maître …)" autoComplete="name" required aria-label="Nom complet" />
          )}
          <input className={input} type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Adresse e-mail" autoComplete="email" inputMode="email" required aria-label="Adresse e-mail" />
          <input
            className={input}
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder={mode === "up" ? "Mot de passe (8 caractères min.)" : "Mot de passe"}
            autoComplete={mode === "up" ? "new-password" : "current-password"}
            minLength={mode === "up" ? 8 : undefined}
            required
            aria-label="Mot de passe"
          />

          {error && (
            <p role="alert" className="rounded-2xl bg-k-claim-bg px-4 py-3 text-[15px] text-k-claim">
              {error}
            </p>
          )}

          <Button big type="submit" disabled={busy} className="mt-1">
            {busy ? "Un instant…" : mode === "in" ? "Se connecter" : "Créer mon compte"}
          </Button>
          <p className="text-center text-[13px] text-ink-soft">Le même compte que Dirham.</p>
        </form>
      </div>
    </div>
  );
}

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CaretRightIcon, MicrophoneIcon, PlayCircleIcon, SignOutIcon } from "@phosphor-icons/react";
import { useState } from "react";
import { DEMO_CLIENT } from "../demo";
import { api, errorText, type LegalCase, type User } from "../api";
import { navigate } from "../router";
import { BottomBar, Button, Card, Failure, Header, Pill, Skeleton } from "../ui";

export function useCatalog() {
  return useQuery({ queryKey: ["catalog"], queryFn: api.catalog, staleTime: Infinity });
}

export function CaseState({ c }: { c: LegalCase }) {
  if (c.status === "opened") return <Pill className="bg-k-amount-bg text-k-amount">Dossier ouvert</Pill>;
  if (c.analysis.status === "running") return <Pill className="bg-k-party-bg text-k-party">Lecture…</Pill>;
  if (c.analysis.status === "failed") return <Pill className="bg-k-claim-bg text-k-claim">Lecture échouée</Pill>;
  return <Pill className="bg-k-date-bg text-k-date">Entretien</Pill>;
}

const ago = (iso: string) => {
  const d = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  const rtf = new Intl.RelativeTimeFormat("fr", { numeric: "auto" });
  if (d < 60) return rtf.format(-d, "minute");
  if (d < 1440) return rtf.format(-Math.round(d / 60), "hour");
  return rtf.format(-Math.round(d / 1440), "day");
};

export function CasesScreen({ user }: { user: User }) {
  const qc = useQueryClient();
  const cases = useQuery({ queryKey: ["cases"], queryFn: api.cases });
  const catalog = useCatalog();
  const typeLabel = (slug: string | null) => catalog.data?.case_types.find((t) => t.slug === slug)?.label ?? "Nature à préciser";

  const [starting, setStarting] = useState(false);
  // The demo is a real case: the agent's interview fills it like any other.
  async function demo() {
    setStarting(true);
    try {
      const c = await api.create(DEMO_CLIENT, "");
      qc.setQueryData(["case", c.id], c);
      navigate(`/cases/${c.id}/live?demo=1`);
    } catch {
      setStarting(false);
    }
  }

  async function signOut() {
    await api.logout().catch(() => undefined);
    qc.clear();
    navigate("/login", true);
  }

  return (
    <>
      <Header
        title="Dossiers"
        sub={`Maître ${user.full_name}`}
        right={
          <button onClick={signOut} aria-label="Se déconnecter" className="flex size-11 items-center justify-center rounded-full text-ink-soft active:bg-line/60">
            <SignOutIcon size={22} />
          </button>
        }
      />

      <div className="pb-32">
        {cases.isPending ? (
          <Skeleton />
        ) : cases.isError ? (
          <Failure text={`Les dossiers n'ont pas pu être chargés. ${errorText(cases.error)}`} retry={() => cases.refetch()} />
        ) : cases.data.length === 0 ? (
          <Card className="px-6 py-10 text-center">
            <p className="font-serif text-[22px] font-semibold">Aucun dossier pour l'instant</p>
            <p className="mx-auto mt-2 max-w-72 text-[15px] leading-relaxed text-ink-soft">
              Une affaire commence par l'écoute du client. Lancez un entretien, dictez ou notez ce qu'il vous dit.
            </p>
          </Card>
        ) : (
          <ul className="flex flex-col gap-2">
            {cases.data.map((c) => (
              <li key={c.id}>
                <button
                  onClick={() => navigate(`/cases/${c.id}`)}
                  className="flex w-full items-center gap-3 rounded-3xl border border-line bg-sheet p-4 text-start active:bg-line/40"
                >
                  <div className="min-w-0 flex-1">
                    <p dir="auto" className="truncate text-[17px] font-semibold">{c.client_name}</p>
                    <p className="mt-0.5 truncate text-[14px] text-ink-soft">
                      {typeLabel(c.case_type)} · {ago(c.updated_at)}
                    </p>
                  </div>
                  <CaseState c={c} />
                  <CaretRightIcon size={16} className="shrink-0 text-ink-soft" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <BottomBar>
        <Button big variant="outline" disabled={starting} onClick={demo} aria-label="Voir la démo">
          <PlayCircleIcon size={22} weight="fill" className="text-gold" />
          Démo
        </Button>
        <Button big className="flex-1" onClick={() => navigate("/new")}>
          <MicrophoneIcon size={22} weight="fill" className="text-gold-bright" />
          Nouvel entretien
        </Button>
      </BottomBar>
    </>
  );
}

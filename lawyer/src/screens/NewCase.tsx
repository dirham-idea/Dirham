import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { MicrophoneIcon } from "@phosphor-icons/react";
import { api, errorText } from "../api";
import { DEMO_CLIENT } from "../demo";
import { navigate } from "../router";
import { BottomBar, Button, Header, cx } from "../ui";
import { useCatalog } from "./Cases";

// Starting an interview creates the case on the server straight away, so
// every sentence heard from then on is saved to it. The name and the type are
// optional: the interview usually tells both.
export function NewCaseScreen() {
  const qc = useQueryClient();
  const catalog = useCatalog();
  const [client, setClient] = useState("");
  const [type, setType] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function start() {
    setError(null);
    setBusy(true);
    try {
      let c = await api.create(client.trim() || DEMO_CLIENT, "");
      if (type) c = await api.update(c.id, { case_type: type });
      qc.setQueryData(["case", c.id], c);
      qc.invalidateQueries({ queryKey: ["cases"] });
      navigate(`/cases/${c.id}/live`, true);
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  }

  return (
    <>
      <Header title="Entretien" back="/" sub="Dirham écoute la conversation et remplit le dossier au fil de l'eau." />
      <div className="flex flex-col gap-6 pb-40">
        <label className="flex flex-col gap-1.5">
          <span className="text-[14px] font-medium text-ink-soft">Client (facultatif)</span>
          <input
            dir="auto"
            value={client}
            onChange={(e) => setClient(e.target.value)}
            placeholder="Il sera relevé pendant l'entretien"
            autoComplete="off"
            className="h-14 rounded-2xl border border-line bg-sheet px-4 text-[18px] outline-none focus:border-gold"
          />
        </label>
        <div>
          <p className="mb-2 text-[14px] font-medium text-ink-soft">Nature de l'affaire (facultatif)</p>
          <div className="flex flex-wrap gap-1.5">
            {catalog.data?.case_types.map((t) => (
              <button
                key={t.slug}
                type="button"
                aria-pressed={type === t.slug}
                onClick={() => setType(type === t.slug ? null : t.slug)}
                className={cx("h-10 rounded-full border px-4 text-[15px]", type === t.slug ? "border-ink bg-ink text-paper" : "border-line bg-sheet")}
              >
                {t.label}
              </button>
            ))}
          </div>
          <p className="mt-2 text-[13px] text-ink-soft">Sans choix, Dirham la propose d'après la conversation.</p>
        </div>
      </div>
      <BottomBar>
        <div className="flex flex-1 flex-col gap-2">
          {error && <p role="alert" className="text-[14px] text-danger">{error}</p>}
          <Button big disabled={busy} onClick={start} className="w-full">
            <MicrophoneIcon size={22} weight="fill" className="text-gold-bright" />
            {busy ? "Ouverture…" : "Commencer l'entretien"}
          </Button>
        </div>
      </BottomBar>
    </>
  );
}

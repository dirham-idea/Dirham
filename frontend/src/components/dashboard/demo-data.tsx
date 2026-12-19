import { useId } from "react";
import { Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { CircleNotchIcon, SparkleIcon, TrashIcon } from "@phosphor-icons/react";
import { api, extractErrorMessage } from "@/actions/api";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";

// DEMO DATA (AGENTS.md "Demo data" exception): the dashboard's buttons for
// `make seed-demo` / `make unseed-demo`. The backend runs the same script
// and hides them (enabled: false) in production.

interface DemoSeedStatus {
  enabled: boolean;
  seeded: boolean;
  projects: { id: string; reference: string; name: string }[];
}

const demoKey = ["demo", "seed"] as const;

export function DemoData() {
  const uid = useId();
  const queryClient = useQueryClient();
  const { data } = useQuery({ queryKey: demoKey, queryFn: () => api.get<DemoSeedStatus>("/demo/seed") });
  const { confirm, confirmDialog } = useConfirm({ title: "", description: "" });

  // Seeding adds an org, dossiers and ~100 contracts: everything the user
  // sees can change, so refresh it all rather than guess which lists.
  const onDone = (status: DemoSeedStatus) => {
    queryClient.setQueryData(demoKey, status);
    queryClient.invalidateQueries();
  };
  const load = useMutation({
    mutationFn: () => api.post<DemoSeedStatus>("/demo/seed"),
    onSuccess: (status) => {
      onDone(status);
      toast.success("Demo data loaded");
    },
    onError: (e) => toast.error(extractErrorMessage(e) || "Couldn't load the demo data"),
  });
  const remove = useMutation({
    mutationFn: () => api.delete<DemoSeedStatus>("/demo/seed"),
    onSuccess: (status) => {
      onDone(status);
      toast.success("Demo data removed");
    },
    onError: (e) => toast.error(extractErrorMessage(e) || "Couldn't remove the demo data"),
  });

  if (!data?.enabled) return null;
  const busy = load.isPending || remove.isPending;

  const onLoad = async () => {
    if (
      data.seeded &&
      !(await confirm({
        title: "Reload the demo data?",
        description: "The demo dossiers are recreated with today's dates. Changes made to them are lost.",
        confirmLabel: "Reload",
      }))
    )
      return;
    load.mutate();
  };
  const onRemove = async () => {
    if (
      !(await confirm({
        title: "Remove the demo data?",
        description: "Deletes the Batimed demo organization, its dossiers and their contracts. Your own contracts stay.",
        confirmLabel: "Remove",
        destructive: true,
      }))
    )
      return;
    remove.mutate();
  };

  return (
    <section aria-labelledby={`${uid}-title`} className="rounded-xl border bg-card px-6 py-5 shadow-island">
      <h2 id={`${uid}-title`} className="text-base font-semibold font-title">
        Demo data
      </h2>
      <p className="mt-1 text-sm text-zinc-600 text-pretty">
        {data.seeded
          ? `Loaded: ${data.projects.length} demo ${data.projects.length === 1 ? "dossier" : "dossiers"} (Batimed).`
          : "Load the Batimed demo: three dossiers with their contracts and findings."}
      </p>
      {data.seeded && data.projects[0] && (
        <Link
          to="/projects/$id"
          params={{ id: data.projects[0].id }}
          className="mt-2 inline-block text-sm font-medium text-orange-800 underline-offset-2 hover:underline"
        >
          Open {data.projects[0].reference}
        </Link>
      )}
      <div className="mt-4 flex flex-wrap gap-2">
        <Button size="sm" variant="outline" onClick={onLoad} disabled={busy}>
          {load.isPending ? <CircleNotchIcon aria-hidden className="animate-spin" /> : <SparkleIcon aria-hidden />}
          {data.seeded ? "Reload demo data" : "Load demo data"}
        </Button>
        {data.seeded && (
          <Button size="sm" variant="outline" onClick={onRemove} disabled={busy}>
            {remove.isPending ? <CircleNotchIcon aria-hidden className="animate-spin" /> : <TrashIcon aria-hidden />}
            Remove demo data
          </Button>
        )}
      </div>
      {confirmDialog}
    </section>
  );
}

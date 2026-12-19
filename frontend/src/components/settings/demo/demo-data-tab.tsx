import { Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ArrowClockwiseIcon, CircleNotchIcon, FlaskIcon, SparkleIcon, TrashIcon } from "@phosphor-icons/react";
import { api, extractErrorMessage } from "@/actions/api";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm";

// DEMO DATA (AGENTS.md "Demo data" exception): the Settings page's buttons
// for `make seed-demo` / `make unseed-demo`, on the deployed server too. The
// backend runs the same script scoped to the signed-in user, so loading or
// removing never touches anyone else's demo. DEMO_SEED_ENABLED=false turns
// it off (enabled: false).

interface DemoSeedStatus {
  enabled: boolean;
  seeded: boolean;
  projects: { id: string; reference: string; name: string }[];
}

const demoKey = ["demo", "seed"] as const;

export function DemoDataTab() {
  const queryClient = useQueryClient();
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: demoKey,
    queryFn: () => api.get<DemoSeedStatus>("/demo/seed"),
  });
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

  const busy = load.isPending || remove.isPending;

  const onLoad = async () => {
    if (
      data?.seeded &&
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
        description:
          "Deletes your Batimed demo organization, its dossiers and their contracts. Your own contracts, and other people's demo data, stay.",
        confirmLabel: "Remove",
        destructive: true,
      }))
    )
      return;
    remove.mutate();
  };

  return (
    <div className="p-6 border rounded-xl shadow-island bg-card">
      <div className="flex items-center gap-3 mb-2">
        <FlaskIcon aria-hidden className="size-5" />
        <h3 className="text-lg font-semibold">Demo data</h3>
      </div>
      {isLoading ? (
        <div className="flex items-center justify-center py-8">
          <CircleNotchIcon aria-label="Loading" className="size-6 animate-spin text-muted-foreground" />
        </div>
      ) : isError || !data ? (
        <div className="space-y-3">
          <p className="text-sm text-zinc-600">Couldn't check the demo data.</p>
          <Button size="sm" variant="outline" onClick={() => refetch()}>
            <ArrowClockwiseIcon aria-hidden />
            Retry
          </Button>
        </div>
      ) : !data.enabled ? (
        <p className="text-sm text-zinc-600 text-pretty">
          Demo data is turned off on this server (DEMO_SEED_ENABLED=false).
        </p>
      ) : (
        <>
          <p className="text-sm text-zinc-600 text-pretty">
            {data.seeded
              ? `Loaded: ${data.projects.length} demo ${data.projects.length === 1 ? "dossier" : "dossiers"} (Batimed), visible only to you and anyone you invite to that organization.`
              : "Load the Batimed demo into your account: three dossiers with their contracts and findings, in a demo organization of your own."}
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
        </>
      )}
      {confirmDialog}
    </div>
  );
}

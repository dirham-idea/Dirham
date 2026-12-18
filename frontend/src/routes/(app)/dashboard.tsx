import { useEffect, useMemo, useState } from "react";
import { useHeader } from "@/stores/header";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { format } from "date-fns";
import { FileArrowUpIcon, NotePencilIcon, PlusIcon, ScanIcon } from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { ReviewRegister } from "@/components/dashboard/review-register";
import { AttentionQueue } from "@/components/dashboard/attention-queue";
import { ActivityChart } from "@/components/dashboard/activity-chart";
import { FindingsBreakdown } from "@/components/dashboard/findings-breakdown";
import { useContractAnalytics } from "@/actions/hooks/use-contracts";
import { approvalsActions } from "@/actions/approvals";
import { ChecksInProgress, isRunning } from "@/components/dashboard/checks-in-progress";
import { CheckBasis } from "@/components/dashboard/check-basis";
import { RecentActivity } from "@/components/dashboard/recent-activity";

export const Route = createFileRoute("/(app)/dashboard")({
  component: RouteComponent,
});

function Skeleton({ className }: { className: string }) {
  return <div aria-hidden className={`rounded-xl border bg-card shadow-island animate-pulse ${className}`} />;
}

function RouteComponent() {
  useHeader("Dashboard");
  // While anything runs, refresh so a finished check moves to its new place.
  const [polling, setPolling] = useState(false);
  const { data, isLoading, error } = useContractAnalytics({ refetchInterval: polling ? 5000 : false });
  const running = useMemo(() => (data?.contracts ?? []).filter(isRunning), [data]);
  useEffect(() => setPolling(running.length > 0), [running.length]);
  const { data: pendingMine } = useQuery({
    queryKey: ["approvals", "mine", "pending-count"],
    queryFn: () => approvalsActions.getMinePendingCount(),
  });
  const toReview = pendingMine?.count ?? 0;
  const waiting = (data?.attention.length ?? 0) + (toReview > 0 ? 1 : 0);

  return (
    <div className="space-y-5 pb-6" aria-busy={isLoading}>
      {/* Status line and the ways to start: the page's two jobs, first. */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm text-zinc-600">{format(new Date(), "EEEE d MMMM yyyy")}</p>
          <p className="mt-0.5 text-lg font-title font-semibold text-pretty">
            {isLoading || !data
              ? "Loading your contracts"
              : waiting === 0
                ? "Nothing is waiting on you"
                : `${waiting} ${waiting === 1 ? "item needs" : "items need"} your attention`}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {/* The sidebar's ＋, spelled out: the one place that offers every way
              to start, drafting from a law template included.
              Dark ink on orange: white on orange is 2.1:1 (DESIGN.md, the orange rule). */}
          <Button asChild className="text-zinc-950 hover:text-zinc-950">
            <Link to="/contracts/create">
              <PlusIcon aria-hidden weight="bold" />
              New contract
            </Link>
          </Button>
          <Button asChild variant="outline">
            <Link to="/contracts/create/upload">
              <FileArrowUpIcon aria-hidden />
              Upload
            </Link>
          </Button>
          <Button asChild variant="outline">
            <Link to="/contracts/create/upload" search={{ mode: "scan" } as never}>
              <ScanIcon aria-hidden />
              Scan
            </Link>
          </Button>
          <Button asChild variant="outline">
            <Link to="/contracts/create/write">
              <NotePencilIcon aria-hidden />
              Write
            </Link>
          </Button>
        </div>
      </div>

      {error ? (
        <div role="alert" className="rounded-xl border bg-card p-6 shadow-island text-sm">
          <p className="font-medium">Couldn't load your contracts.</p>
          <p className="mt-1 text-zinc-600">Check your connection, then refresh the page.</p>
        </div>
      ) : (
        <>
          {data ? <ReviewRegister pipeline={data.pipeline} total={data.total} /> : <Skeleton className="h-[168px]" />}

          <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,8fr)_minmax(0,5fr)] items-start">
            <div className="space-y-5 min-w-0">
              <ChecksInProgress contracts={running} />
              {data ? <AttentionQueue items={data.attention} toReview={toReview} /> : <Skeleton className="h-64" />}
              {data ? <ActivityChart days={data.days} /> : <Skeleton className="h-[420px]" />}
              {data && <RecentActivity contracts={data.contracts} />}
            </div>
            <div className="space-y-5 min-w-0">
              {data ? (
                <FindingsBreakdown
                  severity={data.severity}
                  checkedContracts={data.checkedContracts}
                  domains={data.domains}
                />
              ) : (
                <Skeleton className="h-64" />
              )}
              <CheckBasis />
            </div>
          </div>
        </>
      )}
    </div>
  );
}

import { useHeader } from "@/stores/header";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { StatsCard } from "@/components/dashboard/stats-card";
import { UploadSection } from "@/components/dashboard/upload-section";
import { RecentContracts } from "@/components/dashboard/recent-contracts";
import { useDashboardStats } from "@/actions/hooks/use-contracts";
import { approvalsActions } from "@/actions/approvals";
import { ArrowRightIcon, ClockCounterClockwiseIcon, UserCheckIcon } from "@phosphor-icons/react";

export const Route = createFileRoute("/(app)/dashboard")({
  component: RouteComponent,
});

function RouteComponent() {
  useHeader("Dashboard");
  const { data: stats, isLoading } = useDashboardStats();
  const { data: pendingMine } = useQuery({
    queryKey: ["approvals", "mine", "pending-count"],
    queryFn: () => approvalsActions.getMinePendingCount(),
  });

  const statsData = stats
    ? [
        { title: "All contracts", value: stats.totalContracts, search: {} },
        { title: "Draft or under review", value: stats.pendingContracts, search: { step: "pending" } },
        { title: "Approved or signed", value: stats.completedContracts, search: { step: "completed" } },
        { title: "Rejected", value: stats.discardedContracts, search: { step: "discarded" } },
        // FR-PIPE-08: pipeline state, not the business status buckets above.
        { title: "Not treated yet", value: stats.untreatedContracts, search: { treatment: "untreated" } },
      ]
    : [];

  const toReview = pendingMine?.count ?? 0;
  const untreated = stats?.untreatedContracts ?? 0;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        {isLoading
          ? Array.from({ length: 5 }).map((_, index) => (
              <div key={index} className="p-5 border rounded-xl shadow-island bg-card" aria-hidden>
                <div className="h-4 bg-muted rounded w-3/4 mb-3 animate-pulse" />
                <div className="h-7 bg-muted rounded w-1/3 animate-pulse" />
              </div>
            ))
          : statsData.map((item, index) => (
              // five figures in a 2-column grid: the total takes a full row on phones
              <div key={item.title} className={index === 0 ? "col-span-2 md:col-span-1" : undefined}>
                <StatsCard {...item} />
              </div>
            ))}
      </div>

      {(toReview > 0 || untreated > 0) && (
        <div className="p-5 border rounded-xl shadow-island bg-card">
          <h2 className="text-sm font-semibold mb-3">Needs attention</h2>
          <ul className="divide-y">
            {toReview > 0 && (
              <li>
                <Link
                  to="/contracts"
                  search={{ step: "pending" } as never}
                  className="group flex items-center gap-3 py-2.5 text-sm hover:text-foreground"
                >
                  <UserCheckIcon className="size-4 text-muted-foreground" />
                  <span className="flex-1">
                    {toReview === 1 ? "1 contract is" : `${toReview} contracts are`} waiting for your sign-off
                  </span>
                  <ArrowRightIcon className="size-4 text-muted-foreground group-hover:text-primary" />
                </Link>
              </li>
            )}
            {untreated > 0 && (
              <li>
                <Link
                  to="/contracts"
                  search={{ treatment: "untreated" } as never}
                  className="group flex items-center gap-3 py-2.5 text-sm hover:text-foreground"
                >
                  <ClockCounterClockwiseIcon className="size-4 text-muted-foreground" />
                  <span className="flex-1">
                    {untreated === 1 ? "1 contract hasn't" : `${untreated} contracts haven't`} been fully checked
                  </span>
                  <ArrowRightIcon className="size-4 text-muted-foreground group-hover:text-primary" />
                </Link>
              </li>
            )}
          </ul>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-[5fr_4fr] gap-4 items-start">
        <UploadSection />
        <RecentContracts />
      </div>
    </div>
  );
}

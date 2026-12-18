import { useHeader } from "@/stores/header";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { StatsCard } from "@/components/dashboard/stats-card";
import { UploadSection } from "@/components/dashboard/upload-section";
import { AttentionQueue } from "@/components/dashboard/attention-queue";
import { ActivityChart } from "@/components/dashboard/activity-chart";
import { FindingsBreakdown } from "@/components/dashboard/findings-breakdown";
import { useContractAnalytics } from "@/actions/hooks/use-contracts";
import { approvalsActions } from "@/actions/approvals";

export const Route = createFileRoute("/(app)/dashboard")({
  component: RouteComponent,
});

function Skeleton({ className }: { className: string }) {
  return <div aria-hidden className={`border rounded-xl shadow-island bg-card animate-pulse ${className}`} />;
}

function RouteComponent() {
  useHeader("Dashboard");
  const { data, isLoading, error } = useContractAnalytics();
  const { data: pendingMine } = useQuery({
    queryKey: ["approvals", "mine", "pending-count"],
    queryFn: () => approvalsActions.getMinePendingCount(),
  });

  const figures = data
    ? [
        { title: "All contracts", value: data.total, search: {} },
        { title: "Draft or under review", value: data.open, search: { step: "pending" } },
        { title: "Approved or signed", value: data.closed, search: { step: "completed" } },
        { title: "Rejected", value: data.rejected, search: { step: "discarded" } },
        // FR-PIPE-08: pipeline state, not the business status buckets above.
        { title: "Not treated yet", value: data.untreated, search: { treatment: "untreated" } },
      ]
    : [];

  if (error) {
    return (
      <div role="alert" className="p-6 border rounded-xl shadow-island bg-card text-sm">
        <p className="font-medium">Couldn't load your contracts.</p>
        <p className="mt-1 text-muted-foreground">Check your connection, then refresh the page.</p>
      </div>
    );
  }

  return (
    <div className="space-y-4" aria-busy={isLoading}>
      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        {isLoading
          ? Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className={`h-[92px] ${i === 0 ? "col-span-2 md:col-span-1" : ""}`} />
            ))
          : figures.map((item, index) => (
              // five figures in a 2-column grid: the total takes a full row on phones
              <div key={item.title} className={index === 0 ? "col-span-2 md:col-span-1" : undefined}>
                <StatsCard {...item} />
              </div>
            ))}
      </div>

      {/* Stretched so the queue and the start card end on the same line. */}
      <div className="grid grid-cols-1 lg:grid-cols-[3fr_2fr] gap-4">
        {data ? (
          <AttentionQueue items={data.attention} toReview={pendingMine?.count ?? 0} />
        ) : (
          <Skeleton className="h-72" />
        )}
        <UploadSection />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-[3fr_2fr] gap-4 items-start">
        {data ? <ActivityChart days={data.days} /> : <Skeleton className="h-[420px]" />}
        {data ? (
          <FindingsBreakdown
            severity={data.severity}
            checkedContracts={data.checkedContracts}
            domains={data.domains}
          />
        ) : (
          <Skeleton className="h-[420px]" />
        )}
      </div>
    </div>
  );
}

import { useQuery } from "@tanstack/react-query";
import { contractActions } from "@/actions/contracts";
import { usePolicies } from "@/actions/hooks/use-policies";
import { PolicyStatus } from "@/actions/policies";
import { approvalsActions } from "@/actions/approvals";
import { currentUserQueryOptions } from "@/routes/(app)/route";

export function ProfileStats() {
  const { data: user } = useQuery(currentUserQueryOptions);

  // Same "fetch the org's contracts, count client-side" pattern as
  // getDashboardStats (actions/contracts.ts) — there's no dedicated
  // stats endpoint yet.
  const { data: contracts, isLoading: contractsLoading } = useQuery({
    queryKey: ["contracts", "mine-stat"],
    queryFn: () => contractActions.listContracts({ limit: 1000 }),
  });
  const contractsManaged = contracts?.filter(
    (c) => c.created_by === user?.id
  ).length;

  const { data: policies, isLoading: policiesLoading } = usePolicies(
    { status: PolicyStatus.ACTIVE, created_by: user?.email },
    { enabled: !!user?.email }
  );

  const { data: pendingApprovals, isLoading: approvalsLoading } = useQuery({
    queryKey: ["approvals", "mine", "pending-count"],
    queryFn: approvalsActions.getMinePendingCount,
  });

  const stats = [
    {
      value: contractsLoading ? "…" : (contractsManaged ?? 0),
      label: "Contracts Managed",
    },
    {
      value: policiesLoading ? "…" : (policies?.length ?? 0),
      label: "Active Policies",
    },
    {
      value: approvalsLoading ? "…" : (pendingApprovals?.count ?? 0),
      label: "Pending Approvals",
    },
  ];

  return (
    <div className="grid grid-cols-3 gap-4">
      {stats.map((stat) => (
        <div key={stat.label} className="p-6 border rounded-xl shadow-island bg-card">
          <div className="text-3xl font-bold">{stat.value}</div>
          <p className="text-sm text-muted-foreground mt-1">{stat.label}</p>
        </div>
      ))}
    </div>
  );
}

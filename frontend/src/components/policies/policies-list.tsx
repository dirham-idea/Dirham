import { CircleNotchIcon } from "@phosphor-icons/react";
import { useQuery } from "@tanstack/react-query";
import {
  usePolicies,
  useUpdatePolicy,
  usePolicyCatalog,
} from "@/actions/hooks/use-policies";
import { currentUserQueryOptions } from "@/routes/(app)/route";
import { PolicyStatus } from "@/actions/policies";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import { PolicyStatusDialog } from "./policy-status-dialog";
import { PolicyItem } from "./policy-item";
import { useContractAnalytics } from "@/actions/hooks/use-contracts";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

const ANY_VALUE = "__any__";

export function PoliciesList({ onEdit }: { onEdit: (policyId: string) => void }) {
  const [country, setCountry] = useState("");
  const [policyType, setPolicyType] = useState("");
  const { data: facets } = usePolicyCatalog();
  const { data: currentUser } = useQuery(currentUserQueryOptions);
  const {
    data: policies,
    isLoading,
    error,
  } = usePolicies(
    {
      country: country || undefined,
      policy_type: policyType || undefined,
      // The shared library: mine, my teammates' and the starter policies,
      // never the global discovery pool. Only owners get edit actions.
      library: true,
    },
    { enabled: !!currentUser?.email }
  );
  const updatePolicy = useUpdatePolicy();
  const { data: analytics } = useContractAnalytics();
  // Findings name the policy they come from, so each card can say how often
  // its policy was actually triggered on this user's contracts.
  const findingsByPolicy = useMemo(() => {
    if (!analytics) return undefined;
    const counts = new Map<string, number>();
    for (const c of analytics.contracts) {
      for (const f of c.findings || c.risks || []) {
        for (const name of new Set((f.policy_violations || []).map((v) => v.policy_name))) {
          counts.set(name, (counts.get(name) ?? 0) + 1);
        }
      }
    }
    return counts;
  }, [analytics]);
  const [activatingId, setActivatingId] = useState<string | null>(null);

  const activate = async (id: string) => {
    setActivatingId(id);
    try {
      await updatePolicy.mutateAsync({ id, data: { status: PolicyStatus.ACTIVE } });
      toast.success("Policy activated. Checks now compare contracts against it.");
    } catch {
      toast.error("The policy could not be activated. Try again.");
    } finally {
      setActivatingId(null);
    }
  };
  const [selectedPolicy, setSelectedPolicy] = useState<{
    id: string;
    currentStatus: PolicyStatus;
  } | null>(null);
  const [isDialogOpen, setIsDialogOpen] = useState(false);

  const handleStatusChange = async (newStatus: PolicyStatus) => {
    if (!selectedPolicy) return;

    try {
      await updatePolicy.mutateAsync({
        id: selectedPolicy.id,
        data: {
          status: newStatus,
        },
      });
      toast.success(`Policy is now ${newStatus}`);
      setIsDialogOpen(false);
      setSelectedPolicy(null);
    } catch (error) {
      toast.error("The status could not be changed. Try again.");
    }
  };

  const openStatusDialog = (policyId: string, currentStatus: PolicyStatus) => {
    setSelectedPolicy({ id: policyId, currentStatus });
    setIsDialogOpen(true);
  };

  return (
    <>
      <PolicyStatusDialog
        isOpen={isDialogOpen}
        onOpenChange={setIsDialogOpen}
        currentStatus={selectedPolicy?.currentStatus}
        onStatusChange={handleStatusChange}
        isPending={updatePolicy.isPending}
      />

      <div className="space-y-4">
        <div className="flex flex-wrap items-end gap-3">
          <div className="w-full sm:w-48">
            <Label className="mb-1.5 block text-xs text-zinc-600">Field</Label>
            <Select value={policyType || ANY_VALUE} onValueChange={(v) => setPolicyType(v === ANY_VALUE ? "" : v)}>
              <SelectTrigger className="w-full bg-card" aria-label="Field">
                <SelectValue placeholder="Any field" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={ANY_VALUE}>Any field</SelectItem>
                {(facets?.policy_types || []).map((type) => (
                  <SelectItem key={type} value={type}>
                    {type}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="w-full sm:w-48">
            <Label className="mb-1.5 block text-xs text-zinc-600">Country</Label>
            <Select value={country || ANY_VALUE} onValueChange={(v) => setCountry(v === ANY_VALUE ? "" : v)}>
              <SelectTrigger className="w-full bg-card" aria-label="Country">
                <SelectValue placeholder="Any country" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={ANY_VALUE}>Any country</SelectItem>
                {(facets?.countries || []).map((c) => (
                  <SelectItem key={c} value={c}>
                    {c}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>

        {isLoading && (
          <div className="flex items-center justify-center py-16">
            <CircleNotchIcon className="size-6 animate-spin text-zinc-600" aria-label="Loading policies" />
          </div>
        )}

        {error && (
          <p role="alert" className="rounded-xl border bg-card px-4 py-12 text-center text-sm text-rust">
            The policies could not be loaded. Reload the page to try again.
          </p>
        )}

        {!isLoading && !error && policies && policies.length === 0 && (
          <div className="rounded-xl border border-dashed bg-card px-4 py-16 text-center">
            <p className="font-medium">No policies yet</p>
            <p className="mt-1 text-sm text-zinc-600">
              Add your company&apos;s rules so every check compares contracts against them, not only the law.
            </p>
          </div>
        )}

        {!isLoading && !error && policies && policies.length > 0 && (
          <div className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,20rem),1fr))] items-start gap-4">
            {policies.map((policy) => (
              <PolicyItem
                key={policy.id}
                policy={policy}
                findingsRaised={findingsByPolicy ? (findingsByPolicy.get(policy.name) ?? 0) : undefined}
                onEdit={onEdit}
                onChangeStatus={openStatusDialog}
                onActivate={activate}
                activating={activatingId === policy.id}
                owned={policy.created_by === currentUser?.email}
              />
            ))}
          </div>
        )}
      </div>
    </>
  );
}

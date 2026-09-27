import { Accordion } from "@/components/ui/accordion";
import { CircleNotchIcon } from "@phosphor-icons/react";
import { useQuery } from "@tanstack/react-query";
import {
  usePolicies,
  useUpdatePolicy,
  usePolicyFacets,
} from "@/actions/hooks/use-policies";
import { currentUserQueryOptions } from "@/routes/(app)/route";
import { PolicyStatus } from "@/actions/policies";
import { useState } from "react";
import { toast } from "sonner";
import { PolicyStatusDialog } from "./policy-status-dialog";
import { PolicyItem } from "./policy-item";
import { motion } from "motion/react";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

const ANY_VALUE = "__any__";

export function PoliciesList({
  setActiveTab,
}: {
  setActiveTab: (
    tabId: string,
    additionalSearch?: Record<string, string>
  ) => void;
}) {
  const [country, setCountry] = useState("");
  const [policyType, setPolicyType] = useState("");
  const { data: facets } = usePolicyFacets();
  const { data: currentUser } = useQuery(currentUserQueryOptions);
  const {
    data: policies,
    isLoading,
    error,
  } = usePolicies(
    {
      country: country || undefined,
      policy_type: policyType || undefined,
      // "My library" — only the current user's own created/imported
      // policies, never the global discovery pool.
      created_by: currentUser?.email,
    },
    { enabled: !!currentUser?.email }
  );
  const updatePolicy = useUpdatePolicy();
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
      toast.success(`Policy status changed to ${newStatus}`);
      setIsDialogOpen(false);
      setSelectedPolicy(null);
    } catch (error) {
      toast.error("Failed to update policy status");
    }
  };

  const openStatusDialog = (policyId: string, currentStatus: PolicyStatus) => {
    setSelectedPolicy({ id: policyId, currentStatus });
    setIsDialogOpen(true);
  };

  const handleEdit = (policyId: string) => {
    setActiveTab("edit-policy", { policyId });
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

      <div className="px-6 py-4 border rounded-xl shadow-island bg-card min-h-[calc(90vh-5rem)] mb-2 flex flex-col">
        <div className="flex flex-wrap items-end gap-4 pb-4 border-b mb-2">
          <div className="w-48">
            <Label className="mb-2 block text-xs">Field / Domain</Label>
            <Select
              value={policyType || ANY_VALUE}
              onValueChange={(v) => setPolicyType(v === ANY_VALUE ? "" : v)}
            >
              <SelectTrigger className="w-full bg-muted!">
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
          <div className="w-48">
            <Label className="mb-2 block text-xs">Country</Label>
            <Select
              value={country || ANY_VALUE}
              onValueChange={(v) => setCountry(v === ANY_VALUE ? "" : v)}
            >
              <SelectTrigger className="w-full bg-muted!">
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
        <div className="flex-1 overflow-y-auto overflow-x-hidden">
          {isLoading && (
            <div className="flex items-center justify-center py-12">
              <CircleNotchIcon className="size-6 animate-spin text-muted-foreground" />
            </div>
          )}

          {error && (
            <div className="p-12 border border-dashed rounded-lg text-center">
              <p className="text-destructive">Failed to load policies</p>
            </div>
          )}

          {!isLoading && !error && policies && policies.length === 0 && (
            <div className="p-12 border border-dashed rounded-lg text-center">
              <p className="text-muted-foreground">
                No policies yet. Create your first policy to get started.
              </p>
            </div>
          )}

          {!isLoading && !error && policies && policies.length > 0 && (
            <Accordion type="single" collapsible>
              {policies.map((policy, index) => (
                <motion.div
                  key={policy.id}
                  initial={{ opacity: 0, x: 10 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{
                    duration: 0.2,
                    ease: "easeInOut",
                    delay: index * 0.075,
                  }}
                >
                  <PolicyItem
                    policy={policy}
                    onEdit={handleEdit}
                    onChangeStatus={openStatusDialog}
                  />
                </motion.div>
              ))}
            </Accordion>
          )}
        </div>
      </div>
    </>
  );
}

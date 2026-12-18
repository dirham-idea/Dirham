import { useHeader } from "@/stores/header";
import { createFileRoute } from "@tanstack/react-router";
import { Button } from "@/components/ui/button";
import { useState } from "react";
import { PlusIcon } from "@phosphor-icons/react";
import { PoliciesList } from "@/components/policies/policies-list";
import { PolicySearchDialog } from "@/components/policies/policy-search-dialog";
import { PolicyFormDialog, type PolicyFormMode } from "@/components/policies/policy-form-dialog";

export const Route = createFileRoute("/(app)/policies")({
  component: RouteComponent,
});

function RouteComponent() {
  useHeader("Policies");
  const [searchOpen, setSearchOpen] = useState(false);
  const [formMode, setFormMode] = useState<PolicyFormMode>(null);

  return (
    <>
      <div className="flex items-center justify-between rounded-xl bg-card p-4 shadow-island border border-border">
        <div>
          <h2 className="text-lg font-semibold">Your policy library</h2>
          <p className="text-sm text-muted-foreground mt-0.5">
            Active policies are what the compliance check compares contracts against.
          </p>
        </div>
        <Button onClick={() => setSearchOpen(true)}>
          <PlusIcon className="size-4" />
          Add policy
        </Button>
      </div>

      <PoliciesList onEdit={(policyId) => setFormMode({ edit: policyId })} />

      <PolicySearchDialog
        open={searchOpen}
        onClose={() => setSearchOpen(false)}
        onStartFromScratch={() => {
          setSearchOpen(false);
          setFormMode("new");
        }}
      />

      <PolicyFormDialog mode={formMode} onClose={() => setFormMode(null)} />
    </>
  );
}

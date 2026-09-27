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
  useHeader("Update and manage your policies");
  const [searchOpen, setSearchOpen] = useState(false);
  const [formMode, setFormMode] = useState<PolicyFormMode>(null);

  return (
    <>
      <div className="flex items-center justify-between rounded-xl bg-card p-4 shadow-island border border-border">
        <h2 className="text-lg font-semibold">Policies</h2>
        <Button
          className="bg-primary text-primary-foreground p-2"
          onClick={() => setSearchOpen(true)}
        >
          <PlusIcon size={20} />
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

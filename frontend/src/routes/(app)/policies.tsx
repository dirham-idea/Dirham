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
      <div className="mb-5 flex flex-wrap items-center justify-between gap-4">
        <p className="max-w-xl text-sm text-zinc-600">
          Your company&apos;s own rules. Every check compares contracts against the active ones, alongside Algerian law.
        </p>
        <Button className="text-zinc-950" onClick={() => setSearchOpen(true)}>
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

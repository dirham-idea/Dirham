import { createFileRoute } from "@tanstack/react-router";
import { useHeader } from "@/stores/header";
import { StartContractActions } from "@/components/dashboard/upload-section";

export const Route = createFileRoute("/(app)/contracts/create/")({
  component: RouteComponent,
});

function RouteComponent() {
  useHeader("New contract");

  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">
        Choose how the contract comes in. You can run the checks once it is saved.
      </p>
      <StartContractActions layout="grid" />
    </div>
  );
}

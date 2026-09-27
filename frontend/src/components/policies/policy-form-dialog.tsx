import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import { NewPolicyForm } from "./new-policy-form";
import { EditPolicyForm } from "./edit-policy-form";

export type PolicyFormMode = "new" | { edit: string } | null;

/**
 * PolicyForm's children (NewPolicyForm/EditPolicyForm) were built for the
 * old tabbed /policies page and take a `setActiveTab(tabId)` callback to
 * signal "go back". There's only one place to go back to now (the list),
 * so this just closes the dialog regardless of the tabId argument.
 */
export function PolicyFormDialog({
  mode,
  onClose,
}: {
  mode: PolicyFormMode;
  onClose: () => void;
}) {
  return (
    <Dialog open={mode !== null} onOpenChange={(next) => !next && onClose()}>
      <DialogContent className="max-h-[85vh] overflow-y-auto p-6 max-w-2xl">
        <DialogHeader className="pb-4">
          <DialogTitle>{mode === "new" ? "New policy" : "Edit policy"}</DialogTitle>
          <DialogDescription>
            {mode === "new"
              ? "Write a policy by hand instead of importing or discovering one."
              : "Update this policy's clauses and details."}
          </DialogDescription>
        </DialogHeader>
        {mode === "new" && <NewPolicyForm setActiveTab={onClose} />}
        {mode !== null && mode !== "new" && (
          <EditPolicyForm policyId={mode.edit} setActiveTab={onClose} />
        )}
      </DialogContent>
    </Dialog>
  );
}

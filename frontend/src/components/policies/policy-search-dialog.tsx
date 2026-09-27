import { useState } from "react";
import { useHeader } from "@/stores/header";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import { useImportPolicy } from "@/actions/hooks/use-policies";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { MagnifyingGlassIcon } from "@phosphor-icons/react";
import { usePolicyFacets } from "@/actions/hooks/use-policies";
import { usePolicies } from "@/actions/hooks/use-policies";
import { PolicyStatus, type Policy } from "@/actions/policies";
import { toast } from "sonner";
import { format } from "date-fns";

const ANY_VALUE = "__any__";

export function PolicySearchDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  useHeader("Discover policies for your field and country", 1);

  const [country, setCountry] = useState<string>("");
  const [policyType, setPolicyType] = useState<string>("");
  const [q, setQ] = useState<string>("");

  const { data: facets } = usePolicyFacets();

  const { data: results = [] } = usePolicies({
    country: country || undefined,
    policy_type: policyType || undefined,
    q: q || undefined,
    status: PolicyStatus.ACTIVE,
  }) || [];

  const [previewPolicyId, setPreviewPolicyId] = useState<string | null>(null);
  const [selected, setSelected] = useState<Record<string, boolean>>({});
  const [isSaving, setIsSaving] = useState(false);
  const importPolicy = useImportPolicy();

  const toggleSelected = (policy: Policy) => {
    setSelected((prev) => ({ ...prev, [policy.id]: !prev[policy.id] }));
  };

  const setPolicyTypeValue = (v: string) => {
    setPolicyType(v === ANY_VALUE ? "" : v);
  };

  const setCountryValue = (v: string) => {
    setCountry(v === ANY_VALUE ? "" : v);
  };

  return (
    <div className="max-w-2xl">
      <Dialog open={open} onOpenChange={onClose}>
        <DialogContent className="max-h-[80vh] overflow-y-auto p-6">
          <DialogHeader className="pb-4">
            <DialogTitle>Discover policies</DialogTitle>
            <DialogDescription>
              Search and import policies from the web by country and field / domain
            </DialogDescription>
          </DialogHeader>

          <DialogDescription className="pt-4">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              <div>
                <Label className="mb-2 block">Field / Domain</Label>
                <Select
                  value={policyType || ANY_VALUE}
                  onValueChange={setPolicyTypeValue}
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
              <div>
                <Label className="mb-2 block">Country</Label>
                <Select
                  value={country || ANY_VALUE}
                  onValueChange={setCountryValue}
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
              <div>
                <Label className="mb-2 block">Search</Label>
                <div className="relative">
                  <MagnifyingGlassIcon className="absolute left-2.5 top-1/2 -translate-y-1/2 size-4 text-muted-foreground" />
                  <Input
                    value={q}
                    onChange={(e) => setQ(e.target.value)}
                    placeholder="Search by name or description..."
                    className="bg-muted! pl-8 w-full"
                  />
                </div>
              </div>
            </div>
          </DialogDescription>

          <div className="pt-6 border-t border-border space-y-4">
            {results.length > 0 && (
              <div>
                {results.map((policy) => (
                  <div
                    key={policy.id}
                    className="p-4 border rounded-lg transition-colors cursor-pointer hover:bg-primary/5"
                    onClick={() => setPreviewPolicyId(policy.id)}
                  >
                    <div className="flex items-start gap=3">
                      <input
                        type="checkbox"
                        checked={!!selected[policy.id]}
                        onChange={() => toggleSelected(policy)}
                        className="mt-1 accent-color-primary flex-shrink-0"
                      />
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-medium">{policy.name}</span>
                          <span className="text-xs px-2 py-0.5 rounded bg-muted text-muted-foreground">
                            {policy.policy_type}
                          </span>
                          <span className="text-xs px-2 py-0.5 rounded bg-muted text-muted-foreground">
                            {policy.country}
                          </span>
                        </div>
                        {policy.description && (
                          <p className="text-sm text-muted-foreground mt-1 line-clamp-2">
                            {policy.description}
                          </p>
                        )}
                        <div className="flex items-center gap-3 mt-2 text-xs text-muted-foreground">
                          <span>{policy.clauses.length} clause(s)</span>
                          <span>
                            Updated{" "}
                            {format(new Date(policy.updated_at), "MMM d, yyyy")}
                          </span>
                        </div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {results.length === 0 && (
              <p className="text-center text-muted-foreground">
                No policies match. Try a broader filter.
              </p>
            )}
          </div>

          {/* Preview section - shown when a policy is clicked */}
          {previewPolicyId && results.length > 0 && (
            <div className="pt-6 border-t border-border">
              <PreviewPolicy policy={results.find((p) => p.id === previewPolicyId)!} onClose={() => setPreviewPolicyId(null)} />
            </div>
          )}

          <div className="pt-6 justify-end">
            <Button
              disabled={isSaving}
              className="w-full bg-primary text-primary-foreground"
              onClick={async () => {
                if (Object.keys(selected).length === 0) {
                  toast.error("Select at least one policy to save");
                  return;
                }

                setIsSaving(true);
                try {
                  // Save selected policies to library
                  const selectedIds = Object.keys(selected).filter((id) => selected[id]);
                  for (const id of selectedIds) {
                    const policy = results.find((p) => p.id === id);
                    if (policy) {
                      await importPolicy.mutateAsync({
                        source_policy_id: id,
                        custom_name: policy.name,
                      });
                    }
                  }
                  toast.success(
                    `Saved ${selectedIds.length} policy${selectedIds.length === 1 ? "" : "s"} to your library`
                  );
                  onClose();
                } catch (error) {
                  toast.error("Failed to save policies");
                  console.error(error);
                } finally {
                  setIsSaving(false);
                }
              }}
            >
              {isSaving ? (
                <svg
                  className="size-4 animate-spin"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                >
                  <circle
                    cx="12"
                    cy="12"
                    r="10"
                    strokeWidth="4"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                  <path
                    d="M4 12a8 8 0 018-8 8 8 0 018 8 8 8 0 01-8 8zm0-8a4 4 0 110 8 4 4 0 010-8z"
                  ></path>
                </svg>
              ) : (
                "Add Policy"
              )}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}

/* Preview Policy component */
function PreviewPolicy({ policy, onClose }: { policy: any; onClose: () => void }) {
  const [showFull, setShowFull] = useState(false);

  return (
    <div>
      <div className="p-4 border rounded-lg mb-4">
        <h3 className="font-semibold mb-3">{policy.name}</h3>
        <p className="text-sm text-muted-foreground mb-2">
          <strong>Country:</strong> {policy.country}
        </p>
        <p className="text-sm text-muted-foreground mb-2">
          <strong>Policy Type:</strong> {policy.policy_type}
        </p>
        {policy.description && (
          <p className="text-sm text-muted-foreground mb-3 line-clamp-3">
            {policy.description}
          </p>
        )}
        <div className="flex items-center gap-3 mb-3 text-xs text-muted-foreground">
          <span>{policy.clauses.length} clause(s)</span>
          <span>
            Updated{" "}
            {format(new Date(policy.updated_at), "MMM d, yyyy")}
          </span>
        </div>
      </div>

      {showFull ? (
        <details>
          <summary>Full Policy Details</summary>
          <pre className="bg-muted p-4 rounded overflow-x-auto text-xs mt=2">{JSON.stringify(policy, null, 2)}</pre>
        </details>
      ) : (
        <button
          onClick={() => setShowFull(true)}
          className="w-full text-left hover:text-primary mb=3"
        >
          Show full details
        </button>
      )}

      <div className="pt-4 border-t border-border">
        <Button
          className="w-full justify-end"
          onClick={onClose}
        >
          Close Preview
        </Button>
      </div>
    </div>
  );
}
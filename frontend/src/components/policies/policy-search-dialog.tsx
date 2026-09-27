import { useState } from "react";
import { useHeader } from "@/stores/header";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { MagnifyingGlassIcon } from "@phosphor-icons/react";
import { usePolicyFacets } from "@/actions/hooks/use-policies";
import { usePolicies } from "@/actions/hooks/use-policies";
import { PolicyStatus } from "@/actions/policies";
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

  const toggleSelected = (policy: any) => {
    setSelected((prev) => ({ ...prev, [policy.id]: "selected" }));
  };

  const [selected, setSelected] = useState<Record<string, string>>({});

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

          <div className="pt-6 border-t border-border">
            {results.length > 0 && (
              <div className="space-y-4">
                {results.map((policy) => (
                  <div
                    key={policy.id}
                    className="p-4 border rounded-lg transition-colors cursor-pointer hover:bg-primary/5"
                    onClick={() => setSelected((prev) => ({ ...prev, [policy.id]: "selected" }))}
                  >
                    <div className="flex items-start gap-3">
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
                        {selected[policy.id] && (
                          <div className="mt-2">
                            <Label className="mb-1 block text-xs">
                              Save as (custom name)
                            </Label>
                            <Input
                              value={selected[policy.id] || policy.name}
                              onChange={(e) =>
                                setSelected((prev) => ({
                                  ...prev,
                                  [policy.id]: e.target.value,
                                }))
                              }
                              className="bg-muted! h-8 text-sm w-full"
                              placeholder="Name this policy for your library..."
                            />
                          </div>
                        )}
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

          <div className="pt-6 justify-end">
            <Button className="w-full" onClick={onClose}>
              Close
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}

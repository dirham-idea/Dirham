import { useState } from "react";
import { useHeader } from "@/stores/header";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Loader2, Search, Download } from "lucide-react";
import { toast } from "sonner";
import { format } from "date-fns";
import {
  usePolicies,
  usePolicyFacets,
  useImportPolicy,
} from "@/actions/hooks/use-policies";
import { PolicyStatus, type Policy } from "@/actions/policies";

interface PolicyDiscoveryProps {
  setActiveTab: (tabId: string) => void;
}

const ANY_VALUE = "__any__";

export function PolicyDiscovery({ setActiveTab }: PolicyDiscoveryProps) {
  useHeader("Discover policies for your field and country", 1);

  const [country, setCountry] = useState<string>("");
  const [policyType, setPolicyType] = useState<string>("");
  const [q, setQ] = useState("");
  const [createdBy, setCreatedBy] = useState("");
  const [selected, setSelected] = useState<Record<string, boolean>>({});
  const [customNames, setCustomNames] = useState<Record<string, string>>({});

  const { data: facets } = usePolicyFacets();
  const { data: results, isLoading } = usePolicies({
    country: country || undefined,
    policy_type: policyType || undefined,
    q: q || undefined,
    status: PolicyStatus.ACTIVE,
  });
  const importPolicy = useImportPolicy();

  const selectedIds = Object.keys(selected).filter((id) => selected[id]);

  const toggleSelected = (policy: Policy) => {
    setSelected((prev) => ({ ...prev, [policy.id]: !prev[policy.id] }));
    setCustomNames((prev) =>
      prev[policy.id] ? prev : { ...prev, [policy.id]: policy.name }
    );
  };

  const handleSaveSelected = async () => {
    if (selectedIds.length === 0) {
      toast.error("Select at least one policy to save");
      return;
    }
    if (!createdBy.trim()) {
      toast.error("Please enter your name or email");
      return;
    }

    let successCount = 0;
    for (const id of selectedIds) {
      const customName = (customNames[id] || "").trim();
      if (!customName) continue;
      try {
        await importPolicy.mutateAsync({
          source_policy_id: id,
          custom_name: customName,
          created_by: createdBy,
        });
        successCount++;
      } catch {
        // individual error toast already shown by the mutation
      }
    }

    if (successCount > 0) {
      toast.success(
        `Saved ${successCount} polic${successCount === 1 ? "y" : "ies"} to your library`
      );
      setSelected({});
      setCustomNames({});
      setActiveTab("policies");
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="p-6 border rounded-xl shadow-island bg-card">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <Label className="mb-2 block">Field / Domain</Label>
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
          <div>
            <Label className="mb-2 block">Country</Label>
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
          <div>
            <Label className="mb-2 block">Search</Label>
            <div className="relative">
              <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 size-4 text-muted-foreground" />
              <Input
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Search by name or description..."
                className="bg-muted! pl-8"
              />
            </div>
          </div>
        </div>
      </div>

      <div className="p-6 border rounded-xl shadow-island bg-card min-h-[calc(60vh-6rem)]">
        {isLoading && (
          <div className="flex items-center justify-center py-12">
            <Loader2 className="size-6 animate-spin text-muted-foreground" />
          </div>
        )}

        {!isLoading && results && results.length === 0 && (
          <div className="p-12 border border-dashed rounded-lg text-center">
            <p className="text-muted-foreground">
              No policies match this field/country yet. Try a broader filter.
            </p>
          </div>
        )}

        {!isLoading && results && results.length > 0 && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {results.map((policy) => (
              <div
                key={policy.id}
                className={`p-4 border rounded-lg transition-colors ${
                  selected[policy.id]
                    ? "border-primary bg-primary/5"
                    : "border-border"
                }`}
              >
                <div className="flex items-start gap-3">
                  <Checkbox
                    checked={!!selected[policy.id]}
                    onCheckedChange={() => toggleSelected(policy)}
                    className="mt-1"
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
                      <div className="mt-3">
                        <Label className="mb-1 block text-xs">
                          Save as (custom name)
                        </Label>
                        <Input
                          value={customNames[policy.id] ?? policy.name}
                          onChange={(e) =>
                            setCustomNames((prev) => ({
                              ...prev,
                              [policy.id]: e.target.value,
                            }))
                          }
                          className="bg-muted! h-8 text-sm"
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
      </div>

      {selectedIds.length > 0 && (
        <div className="flex items-center gap-3 justify-end p-4 border rounded-xl shadow-island bg-card">
          <div className="flex-1">
            <Label className="mb-1 block text-xs">Your name or email *</Label>
            <Input
              value={createdBy}
              onChange={(e) => setCreatedBy(e.target.value)}
              placeholder="Your name or email"
              className="bg-muted! max-w-xs"
            />
          </div>
          <Button
            size="lg"
            onClick={handleSaveSelected}
            disabled={importPolicy.isPending}
            className="gap-2"
          >
            {importPolicy.isPending ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <Download className="size-4" />
            )}
            Save {selectedIds.length} selected to library
          </Button>
        </div>
      )}
    </div>
  );
}

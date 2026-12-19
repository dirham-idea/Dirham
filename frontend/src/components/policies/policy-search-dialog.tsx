import { useState } from "react";
import { useHeader } from "@/stores/header";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import {
  useImportPolicy,
  useBulkCreatePolicies,
} from "@/actions/hooks/use-policies";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import {
  ArrowSquareOutIcon,
  CircleNotchIcon,
  GlobeIcon,
  MagnifyingGlassIcon,
  SealCheckIcon,
} from "@phosphor-icons/react";
import { usePolicyCatalog, usePolicies, useRecentDiscoveries } from "@/actions/hooks/use-policies";
import {
  PolicyStatus,
  type DiscoverPoliciesResult,
  type DiscoveredPolicy,
  type Policy,
} from "@/actions/policies";
import { extractErrorMessage } from "@/actions/api";
import { jobsActions, type JobUpdate } from "@/actions/jobs";
import { toast } from "sonner";
import { format } from "date-fns";

const ANY_VALUE = "__any__";

function hostOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}
type DiscoverResult = DiscoverPoliciesResult;
const candidateKey = (c: DiscoveredPolicy) => `${c.source_url}|${c.name.trim().toLowerCase()}`;

type DiscoverState =
  | { status: "idle" }
  | { status: "running"; message: string }
  | { status: "done"; candidates: DiscoveredPolicy[]; noOfficialSource?: string }
  | { status: "error"; message: string };

export function PolicySearchDialog({
  open,
  onClose,
  onStartFromScratch,
}: {
  open: boolean;
  onClose: () => void;
  onStartFromScratch: () => void;
}) {
  // only while the dialog is open, or it renames the policies page behind it
  useHeader(open ? "Find policies for your field and country" : null, 1);

  const [country, setCountry] = useState<string>("");
  const [policyType, setPolicyType] = useState<string>("");

  // The full catalog, not the facets: a new organization has no policy yet, so
  // the values in use would offer no country at all, not even Algeria.
  const { data: facets } = usePolicyCatalog();

  const { data: libraryMatches = [] } = usePolicies({
    country: country || undefined,
    policy_type: policyType || undefined,
    status: PolicyStatus.ACTIVE,
  });

  const [discovery, setDiscovery] = useState<DiscoverState>({ status: "idle" });
  const [selectedLibrary, setSelectedLibrary] = useState<Record<string, boolean>>({});
  const [selectedWeb, setSelectedWeb] = useState<Record<string, boolean>>({});
  const [isSaving, setIsSaving] = useState(false);
  const importPolicy = useImportPolicy();
  const bulkCreate = useBulkCreatePolicies();

  const canSearchWeb = !!country && !!policyType;

  const runWebDiscovery = async () => {
    setDiscovery({ status: "running", message: "Starting…" });
    setSelectedWeb({});
    try {
      const result = await jobsActions.runJob<DiscoverResult>(
        "/templates/discover",
        (update: JobUpdate<DiscoverResult>) => {
          setDiscovery({ status: "running", message: update.stage_message || "Working…" });
        },
        undefined,
        { country, policy_type: policyType }
      );
      setDiscovery({
        status: "done",
        candidates: result.candidates,
        noOfficialSource: result.no_official_source ? result.reason || "No official source found." : undefined,
      });
    } catch (error) {
      setDiscovery({ status: "error", message: extractErrorMessage(error) || "Web discovery failed" });
    }
  };

  const toggleLibrary = (policy: Policy) => {
    setSelectedLibrary((prev) => ({ ...prev, [policy.id]: !prev[policy.id] }));
  };

  const toggleWeb = (candidate: DiscoveredPolicy) => {
    const key = candidateKey(candidate);
    setSelectedWeb((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  // Earlier searches' finds for the field and country picked (all of them
  // when none is), after this search's own, each policy once.
  const { data: recent } = useRecentDiscoveries({ enabled: open });
  const earlier = (recent?.candidates || []).filter(
    (c) => (!country || c.country === country) && (!policyType || c.policy_type === policyType)
  );
  const webCandidates = [...(discovery.status === "done" ? discovery.candidates : []), ...earlier].filter(
    (c, i, all) => all.findIndex((o) => candidateKey(o) === candidateKey(c)) === i
  );
  const selectedCount =
    Object.values(selectedLibrary).filter(Boolean).length +
    Object.values(selectedWeb).filter(Boolean).length;

  const reset = () => {
    setDiscovery({ status: "idle" });
    setSelectedLibrary({});
    setSelectedWeb({});
  };

  const handleAdd = async () => {
    setIsSaving(true);
    try {
      const libraryIds = Object.keys(selectedLibrary).filter((id) => selectedLibrary[id]);
      for (const id of libraryIds) {
        const policy = libraryMatches.find((p) => p.id === id);
        if (policy) {
          await importPolicy.mutateAsync({ source_policy_id: id, custom_name: policy.name });
        }
      }

      const webSelected = webCandidates.filter((c) => selectedWeb[candidateKey(c)]);
      let skipped: string[] = [];
      if (webSelected.length > 0) {
        const result = await bulkCreate.mutateAsync(webSelected);
        skipped = result.skipped;
      }

      const addedCount = libraryIds.length + webSelected.length - skipped.length;
      if (addedCount > 0) {
        toast.success(`Added ${addedCount} polic${addedCount === 1 ? "y" : "ies"} to your library`);
      }
      if (skipped.length > 0) {
        toast.info(`Skipped ${skipped.length} already in your library: ${skipped.join(", ")}`);
      }
      reset();
      onClose();
    } catch (error) {
      toast.error(extractErrorMessage(error) || "Failed to add policies");
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="max-w-2xl">
      <Dialog
        open={open}
        onOpenChange={(next) => {
          if (!next) reset();
          onClose();
        }}
      >
        <DialogContent className="max-h-[85vh] overflow-y-auto p-6">
          <DialogHeader className="pb-4">
            <DialogTitle>Add policies</DialogTitle>
            <DialogDescription>
              Find policies already in your library, or discover them on the web by country and field / domain.
            </DialogDescription>
          </DialogHeader>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div>
              <Label className="mb-2 block">Field / Domain</Label>
              <Select value={policyType || ANY_VALUE} onValueChange={(v) => setPolicyType(v === ANY_VALUE ? "" : v)}>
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
              <Select value={country || ANY_VALUE} onValueChange={(v) => setCountry(v === ANY_VALUE ? "" : v)}>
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

          {/* In your library */}
          <div className="pt-6 border-t border-border space-y-3">
            <div className="flex items-center gap-2 text-sm font-medium">
              <MagnifyingGlassIcon className="size-4" />
              Already in your library
            </div>
            {libraryMatches.length === 0 ? (
              <p className="text-sm text-muted-foreground">No matching active policies yet.</p>
            ) : (
              libraryMatches.map((policy) => (
                <label
                  key={policy.id}
                  className="flex items-start gap-3 p-3 border rounded-lg cursor-pointer hover:bg-primary/5"
                >
                  <input
                    type="checkbox"
                    checked={!!selectedLibrary[policy.id]}
                    onChange={() => toggleLibrary(policy)}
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
                      <p className="text-sm text-muted-foreground mt-1 line-clamp-2">{policy.description}</p>
                    )}
                    <div className="flex items-center gap-3 mt-2 text-xs text-muted-foreground">
                      <span>{policy.clauses.length} clause(s)</span>
                      <span>Updated {format(new Date(policy.updated_at), "MMM d, yyyy")}</span>
                    </div>
                  </div>
                </label>
              ))
            )}
          </div>

          {/* Found on the web */}
          <div className="pt-6 border-t border-border space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-medium">
                <GlobeIcon className="size-4" />
                Found on the web
              </div>
              <Button
                size="sm"
                variant="outline"
                disabled={!canSearchWeb || discovery.status === "running"}
                onClick={runWebDiscovery}
                title={canSearchWeb ? undefined : "Pick a field and a country first"}
              >
                {discovery.status === "running" ? (
                  <CircleNotchIcon className="size-4 animate-spin" />
                ) : (
                  "Search the web"
                )}
              </Button>
            </div>

            {discovery.status === "idle" && (
              <p className="text-sm text-muted-foreground">
                Pick a field and a country, then search the official sources configured for that country.
              </p>
            )}
            {discovery.status === "running" && (
              <p className="text-sm text-muted-foreground">{discovery.message}</p>
            )}
            {discovery.status === "error" && (
              <div className="p-4 border border-dashed rounded-lg text-center space-y-2">
                <p className="text-destructive text-sm">{discovery.message}</p>
                <Button size="sm" variant="outline" onClick={runWebDiscovery}>
                  Retry
                </Button>
              </div>
            )}
            {discovery.status === "done" && discovery.noOfficialSource && (
              <div className="p-4 border border-dashed rounded-lg space-y-1">
                <p className="text-sm font-medium">No official source found</p>
                <p className="text-sm text-muted-foreground">
                  {discovery.noOfficialSource} Only official legal sites are read, so nothing was drafted. You can
                  start from scratch instead.
                </p>
              </div>
            )}
            {discovery.status === "done" && !discovery.noOfficialSource && webCandidates.length === 0 && (
              <p className="text-sm text-muted-foreground">
                The official pages found hold no obligation that could be quoted word for word. Try a broader field.
              </p>
            )}
            {webCandidates.map((candidate) => (
                <label
                  key={candidateKey(candidate)}
                  className="flex items-start gap-3 p-3 border rounded-lg cursor-pointer hover:bg-primary/5"
                >
                  <input
                    type="checkbox"
                    checked={!!selectedWeb[candidateKey(candidate)]}
                    onChange={() => toggleWeb(candidate)}
                    className="mt-1 accent-color-primary flex-shrink-0"
                  />
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-medium">{candidate.name}</span>
                      <span className="text-xs px-2 py-0.5 rounded bg-muted text-muted-foreground">
                        {candidate.clauses.length} clause(s)
                      </span>
                      {candidate.searched_at && (
                        <span className="text-xs text-muted-foreground">
                          Found by an earlier search, {format(new Date(candidate.searched_at), "d MMM yyyy")}
                        </span>
                      )}
                    </div>
                    {candidate.description && (
                      <p className="text-sm text-muted-foreground mt-1 line-clamp-2">{candidate.description}</p>
                    )}
                    <div className="flex items-center gap-2 mt-2 flex-wrap">
                      <span className="inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded bg-green-50 text-green-700 dark:bg-green-950 dark:text-green-300">
                        <SealCheckIcon className="size-3" />
                        Official source · {hostOf(candidate.source_url)}
                      </span>
                      <a
                        href={candidate.source_url}
                        target="_blank"
                        rel="noreferrer"
                        onClick={(e) => e.stopPropagation()}
                        className="inline-flex items-center gap-1 text-xs text-primary hover:underline"
                      >
                        {candidate.source_title || candidate.source_url}
                        <ArrowSquareOutIcon className="size-3" />
                      </a>
                    </div>
                    <ul className="mt-2 space-y-2">
                      {candidate.clauses.map((clause, i) => (
                        <li key={i} className="text-sm border-l-2 pl-3">
                          <p>
                            <span className="font-medium">{clause.title}</span>
                            {clause.article_ref && (
                              <span className="text-xs text-muted-foreground"> · {clause.article_ref}</span>
                            )}
                          </p>
                          <p className="text-muted-foreground">{clause.text}</p>
                          {clause.source_excerpt && (
                            <details className="mt-1" onClick={(e) => e.stopPropagation()}>
                              <summary className="text-xs text-primary cursor-pointer">Official text</summary>
                              <blockquote className="mt-1 text-xs italic text-muted-foreground" dir="auto">
                                “{clause.source_excerpt}”
                              </blockquote>
                            </details>
                          )}
                        </li>
                      ))}
                    </ul>
                  </div>
                </label>
              ))}
          </div>

          <div className="pt-6 flex items-center justify-between gap-3">
            <Button variant="ghost" onClick={onStartFromScratch}>
              Start from scratch
            </Button>
            <Button
              disabled={isSaving || selectedCount === 0}
              className="bg-primary text-primary-foreground"
              onClick={handleAdd}
            >
              {isSaving ? (
                <CircleNotchIcon className="size-4 animate-spin" />
              ) : (
                `Add ${selectedCount || ""} polic${selectedCount === 1 ? "y" : "ies"}`.trim()
              )}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}

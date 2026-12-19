import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { CircleNotchIcon, ShieldCheckIcon, WarningIcon } from "@phosphor-icons/react";
import { Checkbox } from "@/components/ui/checkbox";
import { Button } from "@/components/ui/button";
import { usePolicies } from "@/actions/hooks/use-policies";
import { useOrgSettings } from "@/actions/hooks/use-settings";
import { currentUserQueryOptions } from "@/routes/(app)/route";
import { PolicyStatus, type Policy } from "@/actions/policies";
import { extractErrorMessage } from "@/actions/api";
import { countryName, coveredBy } from "@/lib/countries";

interface PolicySelectorProps {
  onContinue: (policyIds: string[]) => void;
  // FR-COMP-09: ISO codes of the contract's jurisdictions, when known.
  jurisdictions?: string[];
}

// A policy whose clauses never reached the index would match nothing, and
// the backend refuses it (#46).
const usable = (policy: Policy) => policy.index_status !== "failed";

export default function PolicySelector({ onContinue, jurisdictions = [] }: PolicySelectorProps) {
  const { data: currentUser } = useQuery(currentUserQueryOptions);
  const {
    data: policies,
    isLoading,
    error,
    refetch,
    isFetching,
  } = usePolicies(
    {
      status: PolicyStatus.ACTIVE,
      // The shared library (mine, my teammates', the starter policies) —
      // never a stranger's policies or unimported discovery candidates.
      library: true,
    },
    { enabled: !!currentUser?.email }
  );
  const { data: orgSettings } = useOrgSettings();
  const [selected, setSelected] = useState<Record<string, boolean>>({});

  // FR-SET-03: an org with a default policy configured pre-selects only
  // that one; otherwise fall back to checking every active policy.
  useEffect(() => {
    if (!policies) return;
    const defaultId = orgSettings?.default_policy_id;
    if (defaultId && policies.some((p) => p.id === defaultId && usable(p))) {
      setSelected({ [defaultId]: true });
      return;
    }
    // FR-COMP-09: with known jurisdictions, pre-select the policies for them.
    const matching = policies.filter(
      (p) => usable(p) && jurisdictions.some((code) => coveredBy(p.country).has(code))
    );
    if (matching.length) {
      setSelected(Object.fromEntries(matching.map((p) => [p.id, true] as const)));
      return;
    }
    setSelected(
      Object.fromEntries(
        policies.filter(usable).map((p) => [p.id, true] as const)
      )
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [policies, orgSettings, jurisdictions.join(",")]);

  const usableIds = new Set((policies || []).filter(usable).map((p) => p.id));
  const selectedIds = Object.keys(selected).filter(
    (id) => selected[id] && usableIds.has(id)
  );

  // Jurisdictions no policy in the library covers at all, and those the
  // current selection leaves out (the check will report them as gaps).
  const libraryCovered = new Set((policies || []).filter(usable).flatMap((p) => [...coveredBy(p.country)]));
  const selectionCovered = new Set(
    (policies || []).filter((p) => selectedIds.includes(p.id)).flatMap((p) => [...coveredBy(p.country)])
  );
  const noPolicyFor = jurisdictions.filter((c) => !libraryCovered.has(c));
  const leftOut = jurisdictions.filter((c) => libraryCovered.has(c) && !selectionCovered.has(c));
  const nameList = (codes: string[]) => codes.map((c) => `${countryName(c)} (${c})`).join(", ");

  const toggle = (id: string) =>
    setSelected((prev) => ({ ...prev, [id]: !prev[id] }));

  const setAll = (value: boolean) =>
    setSelected(
      Object.fromEntries(
        (policies || []).filter(usable).map((p) => [p.id, value] as const)
      )
    );

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-12">
        <CircleNotchIcon className="size-6 animate-spin text-muted-foreground" />
      </div>
    );
  }

  // A failed fetch must not look like "no policies exist" — that empty
  // state lets the user continue with an empty selection, which silently
  // runs the compliance check unscoped instead of against the policies
  // they actually intended. Block continuing until this loads successfully.
  if (error) {
    return (
      <div className="p-6 border rounded-xl shadow-island bg-card flex flex-col gap-4">
        <div className="flex items-center gap-2">
          <WarningIcon className="size-5 text-destructive" />
          <h3 className="font-medium">Couldn't load your policy library</h3>
        </div>
        <p className="text-sm text-muted-foreground">
          {extractErrorMessage(error) ||
            "Something went wrong loading your saved policies."}
        </p>
        <div className="flex justify-end">
          <Button
            variant="outline"
            onClick={() => refetch()}
            disabled={isFetching}
            className="gap-2"
          >
            {isFetching && <CircleNotchIcon className="size-4 animate-spin" />}
            Retry
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="p-6 border rounded-xl shadow-island bg-card flex flex-col gap-4">
      <div className="flex items-center gap-2">
        <ShieldCheckIcon className="size-5 text-primary" />
        <h3 className="font-medium">Policies to check against</h3>
      </div>

      {(!policies || policies.length === 0) && (
        <div className="p-6 border border-dashed rounded-lg text-center">
          <p className="text-muted-foreground text-sm">
            No active policies in your library yet. You can add policies from
            the Policies page, or continue without one: the contract is then
            checked against the law and a general review, not against your
            policies.
          </p>
        </div>
      )}

      {policies && policies.length > 0 && (
        <>
          <div className="flex justify-end gap-2 text-xs">
            <button
              type="button"
              className="text-primary hover:underline"
              onClick={() => setAll(true)}
            >
              Select all
            </button>
            <span className="text-muted-foreground">/</span>
            <button
              type="button"
              className="text-primary hover:underline"
              onClick={() => setAll(false)}
            >
              Clear
            </button>
          </div>
          <div className="max-h-72 overflow-y-auto space-y-2">
            {policies.map((policy) => (
              <label
                key={policy.id}
                className={`flex items-start gap-3 p-3 border rounded-lg ${
                  usable(policy)
                    ? "cursor-pointer hover:bg-accent/50"
                    : "cursor-not-allowed"
                }`}
              >
                <Checkbox
                  checked={usable(policy) && !!selected[policy.id]}
                  onCheckedChange={() => toggle(policy.id)}
                  disabled={!usable(policy)}
                  className="mt-0.5"
                />
                <div className="flex-1 min-w-0">
                  <div
                    className={`flex items-center gap-2 flex-wrap ${
                      usable(policy) ? "" : "opacity-60"
                    }`}
                  >
                    <span className="font-medium text-sm">{policy.name}</span>
                    <span className="text-xs px-2 py-0.5 rounded bg-muted text-muted-foreground">
                      {policy.policy_type}
                    </span>
                    <span className="text-xs px-2 py-0.5 rounded bg-muted text-muted-foreground">
                      {policy.country}
                    </span>
                  </div>
                  {!usable(policy) && (
                    <p className="text-xs text-amber-700 mt-1">
                      Its clauses could not be indexed when it was saved. Save
                      it again from the Policies page to use it.
                    </p>
                  )}
                </div>
              </label>
            ))}
          </div>
        </>
      )}

      {policies && policies.length > 0 && selectedIds.length === 0 && (
        <p className="text-xs text-muted-foreground">
          No policy selected: the contract will not be checked against your
          policies.
        </p>
      )}

      {noPolicyFor.length > 0 && (
        <p className="text-xs text-amber-700 flex items-start gap-1.5">
          <WarningIcon className="size-4 shrink-0" />
          No policy in your library covers {nameList(noPolicyFor)}. The check will say it wasn't checked against{" "}
          {noPolicyFor.length > 1 ? "them" : "it"}.
        </p>
      )}
      {leftOut.length > 0 && selectedIds.length > 0 && (
        <p className="text-xs text-amber-700 flex items-start gap-1.5">
          <WarningIcon className="size-4 shrink-0" />
          Your selection leaves out {nameList(leftOut)}, a jurisdiction of this contract.
        </p>
      )}

      <div className="flex justify-end">
        <Button onClick={() => onContinue(selectedIds)} size="lg">
          Run Compliance Check
        </Button>
      </div>
    </div>
  );
}

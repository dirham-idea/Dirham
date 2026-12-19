import { CaretDownIcon, PencilSimpleIcon, PowerIcon, WarningIcon } from "@phosphor-icons/react";
import { format } from "date-fns";
import { PolicyStatus, type Policy } from "@/actions/policies";
import { humanize } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const STATUS_CHIP: Record<string, string> = {
  [PolicyStatus.ACTIVE]: "bg-ink text-white",
  [PolicyStatus.DRAFT]: "bg-muted text-zinc-700",
  [PolicyStatus.ARCHIVED]: "border border-border text-zinc-600",
};

interface PolicyItemProps {
  policy: Policy;
  // Findings on the user's contracts that name this policy; undefined while loading.
  findingsRaised?: number;
  onEdit: (policyId: string) => void;
  onChangeStatus: (policyId: string, currentStatus: PolicyStatus) => void;
  onActivate: (policyId: string) => void;
  activating: boolean;
  // Only the owner edits; a teammate's or starter policy is read-only here.
  owned: boolean;
}

const STARTER_OWNER = "seed-script";

export function PolicyItem({ policy, findingsRaised, onEdit, onChangeStatus, onActivate, activating, owned }: PolicyItemProps) {
  const required = policy.clauses.filter((c) => c.mandatory).length;
  const isDraft = policy.status === PolicyStatus.DRAFT;

  return (
    <article
      className={cn(
        "flex flex-col gap-3 rounded-xl border bg-card p-5 shadow-island",
        isDraft && "border-dashed",
      )}
    >
      <div className="flex items-center justify-between gap-3">
        <span className={cn("rounded-full px-2.5 py-0.5 text-xs font-medium capitalize", STATUS_CHIP[policy.status])}>
          {policy.status}
        </span>
        <span className="truncate text-xs text-zinc-600">
          {[humanize(policy.policy_type), policy.country].filter(Boolean).join(", ")}
        </span>
      </div>

      <div>
        <h3 className="font-title text-base font-semibold text-pretty">{policy.name}</h3>
        {policy.description && (
          <p className="mt-1 line-clamp-2 text-sm leading-relaxed text-zinc-600">{policy.description}</p>
        )}
      </div>

      {policy.index_status === "failed" && (
        <p className="flex items-start gap-2 rounded-lg bg-sev-critical/10 px-3 py-2 text-xs text-rust">
          <WarningIcon className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
          Checks skip this policy until it is saved again.
        </p>
      )}

      <dl className="mt-auto grid grid-cols-3 gap-3 border-t pt-3">
        <div>
          <dt className="text-xs text-zinc-600">Rules</dt>
          <dd className="mt-0.5 font-semibold tabular-nums">{policy.clauses.length}</dd>
        </div>
        <div>
          <dt className="text-xs text-zinc-600">Required</dt>
          <dd className="mt-0.5 font-semibold tabular-nums">{required}</dd>
        </div>
        <div>
          <dt className="text-xs text-zinc-600">Findings raised</dt>
          <dd className="mt-0.5 font-semibold tabular-nums">{findingsRaised ?? "—"}</dd>
        </div>
      </dl>

      {policy.clauses.length > 0 && (
        <details className="group text-sm">
          <summary className="flex cursor-pointer list-none items-center gap-1 rounded text-sm font-medium text-zinc-700 hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring">
            <CaretDownIcon className="size-3.5 transition-transform group-open:rotate-180" aria-hidden="true" />
            Show the rules
          </summary>
          <ol className="mt-3 space-y-3">
            {policy.clauses.map((clause, i) => (
              <li key={clause.clause_id} className="flex gap-2">
                <span className="w-5 shrink-0 tabular-nums text-zinc-600">{i + 1}.</span>
                <div>
                  <p className="font-medium">
                    {clause.title}
                    {clause.mandatory && <span className="ms-2 text-xs font-normal text-rust">Required</span>}
                  </p>
                  <p className="text-zinc-600">{clause.text}</p>
                </div>
              </li>
            ))}
          </ol>
        </details>
      )}

      <div className="flex flex-wrap items-center gap-2">
        {!owned && (
          <span className="text-xs text-zinc-600">
            {policy.created_by === STARTER_OWNER ? "Starter policy" : `Shared by ${policy.created_by}`}, read-only
          </span>
        )}
        {owned && isDraft && (
          <Button size="sm" className="text-zinc-950" disabled={activating} onClick={() => onActivate(policy.id)}>
            <PowerIcon className="size-4" />
            {activating ? "Activating…" : "Activate"}
          </Button>
        )}
        {owned && (
          <Button size="sm" variant="outline" onClick={() => onEdit(policy.id)}>
            <PencilSimpleIcon className="size-4" />
            Edit
          </Button>
        )}
        {owned && !isDraft && (
          <Button size="sm" variant="outline" onClick={() => onChangeStatus(policy.id, policy.status)}>
            Change status
          </Button>
        )}
        <span className="ms-auto text-xs tabular-nums text-zinc-600">
          Version {policy.version}, {format(new Date(policy.updated_at), "d MMM yyyy")}
        </span>
      </div>
    </article>
  );
}

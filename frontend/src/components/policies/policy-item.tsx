import {
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { PencilSimpleIcon, PowerIcon, WarningIcon } from "@phosphor-icons/react";
import { format } from "date-fns";
import { PolicyStatus, type Policy } from "@/actions/policies";
import { humanize } from "@/lib/format";

// The actions sit inside the accordion's trigger <button>, so they can't be
// <button>s themselves; this gives the divs the same keyboard behaviour.
function actionProps(label: string, onActivate: () => void) {
  return {
    role: "button" as const,
    tabIndex: 0,
    "aria-label": label,
    title: label,
    onClick: onActivate,
    onKeyDown: (e: React.KeyboardEvent) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        onActivate();
      }
    },
  };
}

interface PolicyItemProps {
  policy: Policy;
  onEdit: (policyId: string) => void;
  onChangeStatus: (policyId: string, currentStatus: PolicyStatus) => void;
}

export function PolicyItem({
  policy,
  onEdit,
  onChangeStatus,
}: PolicyItemProps) {
  return (
    <AccordionItem
      key={policy.id}
      value={policy.id}
      className="border-b last:border-0"
    >
      <AccordionTrigger className="py-3 hover:no-underline">
        <div className="flex items-center justify-between w-full pr-4">
          <div className="flex-1">
            <div className="flex items-center gap-3">
              <span className="font-medium">{policy.name}</span>
              <span className="text-xs px-2 py-0.5 rounded bg-muted text-muted-foreground">
                {humanize(policy.policy_type)}
              </span>
              <span className="text-xs px-2 py-0.5 rounded bg-muted text-muted-foreground capitalize">
                Country: {policy.country}
              </span>
              <span
                className={`text-xs px-2 py-0.5 rounded capitalize ${
                  policy.status === PolicyStatus.ACTIVE
                    ? "bg-green-500/10 text-green-700"
                    : policy.status === PolicyStatus.DRAFT
                    ? "bg-amber-500/10 text-amber-700"
                    : policy.status === PolicyStatus.ARCHIVED
                    ? "bg-gray-500/10 text-gray-700"
                    : "bg-red-500/10 text-red-700"
                }`}
              >
                {policy.status}
              </span>
              {policy.index_status === "failed" && (
                <span
                  className="inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded bg-amber-500/10 text-amber-700"
                  title={policy.index_error ?? undefined}
                >
                  <WarningIcon className="size-3.5" aria-hidden />
                  Not indexed: save it again
                </span>
              )}
            </div>
            <div className="flex items-center gap-4 mt-1 text-xs text-muted-foreground">
              <span>Version {policy.version}</span>
              <span className="tabular-nums">
                Updated {format(new Date(policy.updated_at), "d MMM yyyy, HH:mm")}
              </span>
              {policy.created_by?.includes("@") && <span>Added by {policy.created_by}</span>}
              {policy.source_policy_id && <span>Imported from discovery</span>}
            </div>
          </div>
          <div
            className="flex items-center gap-2"
            onClick={(e) => e.stopPropagation()}
          >
            <div
              className="flex items-center gap-1.5 px-2 py-1.5 text-xs hover:bg-accent rounded-md transition-colors focus-visible:outline-2 focus-visible:outline-primary"
              {...actionProps("Edit policy", () => onEdit(policy.id))}
            >
              <PencilSimpleIcon className="size-4" />
              <span className="hidden sm:inline">Edit</span>
            </div>
            <div
              className="flex items-center gap-1.5 px-2 py-1.5 text-xs hover:bg-accent rounded-md transition-colors focus-visible:outline-2 focus-visible:outline-primary"
              {...actionProps("Change status", () => onChangeStatus(policy.id, policy.status))}
            >
              <PowerIcon className="size-4" />
              <span className="hidden sm:inline">Status</span>
            </div>
          </div>
        </div>
      </AccordionTrigger>
      <AccordionContent className="pb-4">
        {policy.description && (
          <div className="mb-4 p-2 bg-muted/50 rounded-sm">
            <p className="text-sm text-muted-foreground">
              {policy.description}
            </p>
          </div>
        )}
        <div className="space-y-3">
          {policy.clauses.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              No clauses defined yet.
            </p>
          ) : (
            policy.clauses.map((clause, index) => (
              <div
                key={clause.clause_id}
                className="flex items-start gap-2 text-sm"
              >
                <span className="font-bold font-title text-muted-foreground shrink-0">
                  {index + 1}.
                </span>
                <div className="flex-1">
                  <div className="font-medium">{clause.title}</div>
                  <div className="text-muted-foreground">{clause.text}</div>
                  {clause.mandatory && (
                    <span className="text-xs text-primary mt-1 inline-block">
                      Required
                    </span>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      </AccordionContent>
    </AccordionItem>
  );
}

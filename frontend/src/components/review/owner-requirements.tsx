import { useState } from "react";
import { ArrowCounterClockwiseIcon, CircleNotchIcon, ListChecksIcon, PlusIcon, TrashIcon } from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { extractErrorMessage } from "@/actions/api";
import type { Clause } from "@/actions/contracts";
import { useCreateRequirement, useDeleteRequirement, useRequirements } from "@/actions/hooks/use-review-rounds";

const TOPIC = "__topic__";

interface OwnerRequirementsProps {
  contractId: string;
  clauses: Clause[];
  canEdit: boolean;
}

// FR-REV-06: what the owner expects from the counterparty's next version.
// Short and structured on purpose: the requirement check (#80) treats the
// text as data, never as an instruction.
export function OwnerRequirements({ contractId, clauses, canEdit }: OwnerRequirementsProps) {
  const { data: requirements, isLoading, error, refetch } = useRequirements(contractId);
  const create = useCreateRequirement(contractId);
  const remove = useDeleteRequirement(contractId);
  const [target, setTarget] = useState<string>("");
  const [topic, setTopic] = useState("");
  const [expected, setExpected] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const isTopic = target === TOPIC;
  const ready = !!target && (!isTopic || !!topic.trim()) && !!expected.trim();
  const clauseLabel = (id: string) => {
    const c = clauses.find((x) => String(x.clause_id) === id);
    return c ? `Clause ${c.clause_id}${c.heading ? ` · ${c.heading}` : ""}` : `Clause ${id}`;
  };

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    create.mutate(
      {
        target_clause_id: isTopic ? null : target,
        target_topic: isTopic ? topic.trim() : null,
        expected: expected.trim(),
      },
      {
        onSuccess: () => {
          setTarget("");
          setTopic("");
          setExpected("");
        },
        onError: (err) => setFormError(extractErrorMessage(err)),
      }
    );
  };

  return (
    <div className="p-6 border rounded-xl shadow-island bg-card">
      <h3 className="text-lg font-semibold flex items-center gap-2 mb-1">
        <ListChecksIcon className="size-5" />
        Requirements for next version
      </h3>
      <p className="text-sm text-muted-foreground mb-4">
        What you expect the counterparty's next version to change. The next version is checked against them.
      </p>

      {isLoading && (
        <div className="space-y-2">
          {[0, 1].map((i) => (
            <div key={i} className="h-10 bg-muted rounded-lg animate-pulse" />
          ))}
        </div>
      )}

      {!isLoading && error && (
        <div className="text-center py-4">
          <p className="text-sm text-muted-foreground mb-3">Couldn't load the requirements.</p>
          <Button variant="outline" size="sm" onClick={() => refetch()}>
            <ArrowCounterClockwiseIcon className="size-4" />
            Retry
          </Button>
        </div>
      )}

      {!isLoading && !error && requirements?.length === 0 && (
        <p className="text-sm text-muted-foreground py-2">
          No requirements yet. Add what the next version must change.
        </p>
      )}

      {!isLoading && !error && !!requirements?.length && (
        <ul className="space-y-2 mb-4">
          {requirements.map((r) => (
            <li key={r.id} className="flex items-start justify-between gap-3 p-3 rounded-lg border border-border/50">
              <div className="min-w-0">
                <p className="text-xs text-muted-foreground">
                  {r.target_clause_id ? clauseLabel(r.target_clause_id) : `Topic: ${r.target_topic}`} · for v
                  {r.for_version} or later
                </p>
                <p className="text-sm" dir="auto">
                  {r.expected}
                </p>
              </div>
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label="Remove this requirement"
                disabled={!canEdit || remove.isPending}
                title={!canEdit ? "Requires Editor role or higher" : undefined}
                onClick={() => remove.mutate(r.id)}
              >
                <TrashIcon className="size-4" />
              </Button>
            </li>
          ))}
        </ul>
      )}

      <form onSubmit={submit} className="grid gap-3 sm:grid-cols-[minmax(0,14rem)_1fr_auto] sm:items-end">
        <div className="space-y-1.5">
          <Label htmlFor="req-target">Target</Label>
          <Select value={target} onValueChange={setTarget} disabled={!canEdit}>
            <SelectTrigger id="req-target" className="w-full">
              <SelectValue placeholder="Choose a clause" />
            </SelectTrigger>
            <SelectContent>
              {clauses.map((c) => (
                <SelectItem key={c.clause_id} value={String(c.clause_id)}>
                  {clauseLabel(String(c.clause_id))}
                </SelectItem>
              ))}
              <SelectItem value={TOPIC}>A topic, not one clause</SelectItem>
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="req-expected">{isTopic ? "Topic and expectation" : "Expectation"}</Label>
          <div className="flex flex-col gap-2">
            {isTopic && (
              <Input
                id="req-topic"
                aria-label="Topic"
                maxLength={80}
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                placeholder="Working time"
              />
            )}
            <Input
              id="req-expected"
              dir="auto"
              maxLength={300}
              value={expected}
              onChange={(e) => setExpected(e.target.value)}
              placeholder="Trial period of six months at most"
              disabled={!canEdit}
              aria-invalid={!!formError}
              aria-describedby={formError ? "req-error" : undefined}
            />
          </div>
        </div>
        <Button
          type="submit"
          variant="outline"
          disabled={!canEdit || !ready || create.isPending}
          title={!canEdit ? "Requires Editor role or higher" : !ready ? "Choose a target and write the expectation" : undefined}
        >
          {create.isPending ? <CircleNotchIcon className="size-4 animate-spin" /> : <PlusIcon className="size-4" />}
          {create.isPending ? "Adding…" : "Add requirement"}
        </Button>
        {formError && (
          <p id="req-error" className="text-xs text-destructive sm:col-span-3">
            {formError}
          </p>
        )}
      </form>
    </div>
  );
}

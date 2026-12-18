import { invalidateContract } from "@/actions/hooks/use-contracts";
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { CircleNotchIcon, GlobeHemisphereWestIcon, PencilSimpleIcon, PlusIcon, TrashIcon, WarningIcon } from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { extractErrorMessage } from "@/actions/api";
import {
  contractActions,
  type JurisdictionFact,
  type JurisdictionField,
  type JurisdictionsRecord,
} from "@/actions/contracts";
import { COUNTRIES, countryName } from "@/lib/countries";

const LABEL: Record<JurisdictionField, string> = {
  governing_law: "Governing law",
  parties: "Parties",
  place_of_performance: "Place of performance",
  forum: "Disputes heard by",
};

const NONE = "__none__";

function CountrySelect({ id, value, onChange }: { id?: string; value: string | null; onChange: (v: string | null) => void }) {
  return (
    <Select value={value ?? NONE} onValueChange={(v) => onChange(v === NONE ? null : v)}>
      <SelectTrigger id={id} className="w-full">
        <SelectValue placeholder="Choose a country" />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={NONE}>Not stated in the contract</SelectItem>
        {COUNTRIES.map((c) => (
          <SelectItem key={c.code} value={c.code}>
            {c.name} ({c.code})
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

function display(field: JurisdictionField, fact: JurisdictionFact<unknown> | undefined): string {
  if (!fact || fact.status === "absent") return "Not stated";
  if (fact.status === "unclear") return "Unclear";
  const v = fact.value as never;
  if (field === "parties") {
    return ((v as { name: string; country: string | null }[]) ?? [])
      .map((p) => (p.country ? `${p.name} (${p.country})` : p.name))
      .join(", ");
  }
  if (field === "forum") {
    const f = v as { type: string; seat: string | null; country: string | null };
    return [f.type === "arbitration" ? "Arbitration" : "Court", f.seat, f.country].filter(Boolean).join(" · ");
  }
  return `${countryName(v as string)} (${v})`;
}

function EditDialog({
  contractId,
  field,
  fact,
  onClose,
}: {
  contractId: string;
  field: JurisdictionField;
  fact: JurisdictionFact<unknown> | undefined;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const initial = fact?.status === "found" ? fact.value : null;
  const [country, setCountry] = useState<string | null>(typeof initial === "string" ? initial : null);
  const [parties, setParties] = useState<{ name: string; country: string | null }[]>(
    field === "parties" && Array.isArray(initial) ? (initial as { name: string; country: string | null }[]) : []
  );
  const f = field === "forum" && initial ? (initial as { type: "court" | "arbitration"; seat: string | null; country: string | null }) : null;
  const [forumType, setForumType] = useState<"court" | "arbitration" | null>(f?.type ?? null);
  const [seat, setSeat] = useState(f?.seat ?? "");
  const [forumCountry, setForumCountry] = useState<string | null>(f?.country ?? null);
  const [error, setError] = useState<string | null>(null);

  const value =
    field === "parties"
      ? parties.filter((p) => p.name.trim()).length
        ? parties.filter((p) => p.name.trim())
        : null
      : field === "forum"
        ? forumType
          ? { type: forumType, seat: seat.trim() || null, country: forumCountry }
          : null
        : country;

  const save = useMutation({
    mutationFn: () => contractActions.updateJurisdiction(contractId, field, value),
    onSuccess: () => {
      toast.success(`${LABEL[field]} saved`);
      invalidateContract(queryClient, contractId);
      onClose();
    },
    onError: (err) => setError(extractErrorMessage(err)),
  });

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Edit {LABEL[field].toLowerCase()}</DialogTitle>
          <DialogDescription>
            Your value replaces what was read from the contract, and later readings won't change it.
          </DialogDescription>
        </DialogHeader>
        {(field === "governing_law" || field === "place_of_performance") && (
          <div className="space-y-1.5">
            <Label htmlFor="jur-country">Country</Label>
            <CountrySelect id="jur-country" value={country} onChange={setCountry} />
          </div>
        )}
        {field === "parties" && (
          <div className="space-y-2">
            {parties.map((p, i) => (
              <div key={i} className="grid grid-cols-[1fr_12rem_auto] gap-2 items-center">
                <Input
                  aria-label={`Party ${i + 1} name`}
                  dir="auto"
                  value={p.name}
                  maxLength={200}
                  onChange={(e) => setParties(parties.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))}
                />
                <CountrySelect
                  value={p.country}
                  onChange={(c) => setParties(parties.map((x, j) => (j === i ? { ...x, country: c } : x)))}
                />
                <Button
                  variant="ghost"
                  size="icon-sm"
                  aria-label={`Remove party ${i + 1}`}
                  onClick={() => setParties(parties.filter((_, j) => j !== i))}
                >
                  <TrashIcon className="size-4" />
                </Button>
              </div>
            ))}
            <Button variant="outline" size="sm" onClick={() => setParties([...parties, { name: "", country: null }])}>
              <PlusIcon className="size-4" />
              Add a party
            </Button>
          </div>
        )}
        {field === "forum" && (
          <div className="space-y-3">
            <div className="space-y-1.5">
              <Label htmlFor="jur-forum-type">Type</Label>
              <Select value={forumType ?? NONE} onValueChange={(v) => setForumType(v === NONE ? null : (v as "court" | "arbitration"))}>
                <SelectTrigger id="jur-forum-type" className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={NONE}>Not stated in the contract</SelectItem>
                  <SelectItem value="court">Court</SelectItem>
                  <SelectItem value="arbitration">Arbitration</SelectItem>
                </SelectContent>
              </Select>
            </div>
            {forumType && (
              <>
                <div className="space-y-1.5">
                  <Label htmlFor="jur-seat">Seat</Label>
                  <Input id="jur-seat" dir="auto" maxLength={200} value={seat} onChange={(e) => setSeat(e.target.value)} placeholder="Tribunal d'Alger" />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="jur-forum-country">Country</Label>
                  <CountrySelect id="jur-forum-country" value={forumCountry} onChange={setForumCountry} />
                </div>
              </>
            )}
          </div>
        )}
        {error && <p className="text-xs text-destructive">{error}</p>}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={() => save.mutate()} disabled={save.isPending}>
            {save.isPending && <CircleNotchIcon className="size-4 animate-spin" />}
            {save.isPending ? "Saving…" : "Save"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

// FR-COMP-09: the laws this contract touches, each with the clause it was
// read from. Editors can correct a field.
export function ContractJurisdictions({
  contractId,
  record,
  canEdit,
  onNavigateToClause,
}: {
  contractId: string;
  record: JurisdictionsRecord | null | undefined;
  canEdit: boolean;
  onNavigateToClause?: (clauseId: string) => void;
}) {
  const [editing, setEditing] = useState<JurisdictionField | null>(null);
  if (!record) return null;
  const values = record.values ?? {};

  return (
    <div className="p-6 border rounded-xl shadow-island bg-card">
      <h3 className="text-lg font-semibold flex items-center gap-2 mb-1">
        <GlobeHemisphereWestIcon className="size-5" />
        Jurisdictions
      </h3>
      <p className="text-sm text-muted-foreground mb-4">
        The laws this contract touches. Policy checks say which of them no selected policy covers.
      </p>
      {record.status === "failed" && (
        <p className="text-sm text-destructive flex items-center gap-2 mb-3">
          <WarningIcon className="size-4" />
          Couldn't read the jurisdictions: {record.error}. They're read again when the clauses are extracted.
        </p>
      )}
      {record.stale && (
        <p className="text-xs text-amber-700 mb-3">The contract changed since they were read. Extract the clauses again to update them.</p>
      )}
      <dl className="grid gap-3 sm:grid-cols-2">
        {(Object.keys(LABEL) as JurisdictionField[]).map((field) => {
          const fact = values[field] as JurisdictionFact<unknown> | undefined;
          return (
            <div key={field} className="p-3 rounded-lg border border-border/60">
              <div className="flex items-start justify-between gap-2">
                <dt className="text-xs font-semibold uppercase text-muted-foreground">{LABEL[field]}</dt>
                <Button
                  variant="ghost"
                  size="icon-sm"
                  aria-label={`Edit ${LABEL[field].toLowerCase()}`}
                  disabled={!canEdit}
                  title={!canEdit ? "Requires Editor role or higher" : undefined}
                  onClick={() => setEditing(field)}
                >
                  <PencilSimpleIcon className="size-4" />
                </Button>
              </div>
              <dd className="text-sm" dir="auto">
                {display(field, fact)}
              </dd>
              {fact?.clause_id && (
                <dd className="text-xs text-muted-foreground mt-1">
                  {onNavigateToClause ? (
                    <button
                      type="button"
                      className="text-primary hover:underline"
                      onClick={() => onNavigateToClause(String(fact.clause_id))}
                    >
                      Clause {fact.clause_id}
                    </button>
                  ) : (
                    `Clause ${fact.clause_id}`
                  )}
                  {fact.source_quote && <span dir="auto">: “{fact.source_quote}”</span>}
                </dd>
              )}
              {(record.user_set ?? []).includes(field) && <dd className="text-xs text-muted-foreground mt-1">{fact?.note ?? "Set by an editor"}</dd>}
              {fact?.status === "unclear" && fact.note && !(record.user_set ?? []).includes(field) && (
                <dd className="text-xs text-amber-700 mt-1">{fact.note}</dd>
              )}
            </div>
          );
        })}
      </dl>
      {editing && (
        <EditDialog contractId={contractId} field={editing} fact={values[editing] as JurisdictionFact<unknown> | undefined} onClose={() => setEditing(null)} />
      )}
    </div>
  );
}

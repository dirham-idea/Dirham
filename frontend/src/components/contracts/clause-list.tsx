import { FileMagnifyingGlassIcon, ListBulletsIcon } from "@phosphor-icons/react";
import { ClauseItem } from "./clause-item";
import type { Clause, ComplianceFinding } from "@/actions/contracts";

interface ClauseListProps {
  clauses: Clause[];
  findings: ComplianceFinding[];
  onRegenerateClick?: (clause: Clause) => void;
  // Whether clause extraction has actually run for this contract — lets us
  // tell "hasn't been processed yet" apart from "was processed and
  // genuinely found nothing" (e.g. a blank/unreadable scan), which used to
  // show the same generic message either way.
  hasBeenProcessed?: boolean;
  // The clause a risk finding deep-linked to (FR-UI-03) — rings it so the
  // jump from the Overview tab is visible.
  highlightedClauseId?: string | null;
  // Drafted from a law template: fixes come from the template, not the AI.
  fromTemplate?: boolean;
}

export function ClauseList({
  clauses,
  findings,
  onRegenerateClick,
  hasBeenProcessed = true,
  highlightedClauseId,
  fromTemplate = false,
}: ClauseListProps) {
  if (!clauses || clauses.length === 0) {
    if (!hasBeenProcessed) {
      return (
        <div className="text-center py-12 text-muted-foreground">
          <ListBulletsIcon className="size-12 mx-auto mb-4 opacity-50" />
          <p>No clauses extracted yet</p>
          <p className="text-xs mt-2">
            Clauses will appear here after processing
          </p>
        </div>
      );
    }

    return (
      <div className="text-center py-12 text-muted-foreground">
        <FileMagnifyingGlassIcon className="size-12 mx-auto mb-4 opacity-50" />
        <p>No clauses were found in this document</p>
        <p className="text-xs mt-2 max-w-sm mx-auto">
          The AI read through the whole document but couldn't find any
          contract clauses — this usually means the scan came out blank or
          unreadable, or the document isn't actually a contract.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {clauses.map((clause, index) => (
        <ClauseItem
          key={clause.clause_id || index}
          clause={clause}
          index={index}
          findings={findings}
          onRegenerateClick={onRegenerateClick}
          fromTemplate={fromTemplate}
          highlighted={!!clause.clause_id && clause.clause_id === highlightedClauseId}
        />
      ))}
    </div>
  );
}

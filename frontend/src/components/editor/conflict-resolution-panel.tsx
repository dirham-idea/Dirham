import { WarningCircleIcon } from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { diffLines } from "@/lib/line-diff";
import type { VersionConflict } from "@/actions/api";

interface ConflictResolutionPanelProps {
  conflict: VersionConflict;
  myContent: string;
  onKeepMine: () => void;
  onKeepTheirs: () => void;
  isSaving?: boolean;
}

// #81: a stale save used to be a bare "reload — your edits are gone"
// banner. This shows what actually changed and lets the user choose
// which side wins, instead of silently discarding one of them.
export function ConflictResolutionPanel({
  conflict,
  myContent,
  onKeepMine,
  onKeepTheirs,
  isSaving,
}: ConflictResolutionPanelProps) {
  const theirContent = conflict.currentContent ?? "";
  const diff = diffLines(theirContent, myContent);
  const hasContentDiff = diff.some((line) => line.type !== "same");

  return (
    <div className="p-5 border-2 border-destructive/40 rounded-xl shadow-island bg-card space-y-4">
      <div className="flex items-start gap-3">
        <WarningCircleIcon className="size-5 text-destructive shrink-0 mt-0.5" />
        <div>
          <h3 className="text-sm font-semibold text-destructive">
            Someone else saved changes while you were editing
          </h3>
          <p className="text-sm text-muted-foreground mt-1">
            This contract is now at version {conflict.currentVersion}. Review what changed
            below, then choose whether to keep your draft or theirs.
          </p>
        </div>
      </div>

      {hasContentDiff ? (
        <div className="border rounded-lg overflow-hidden">
          <div className="grid grid-cols-2 bg-muted/60 text-xs font-semibold">
            <div className="p-2 border-r">Their version (saved)</div>
            <div className="p-2">Your draft (unsaved)</div>
          </div>
          <div className="max-h-80 overflow-y-auto font-mono text-xs">
            {diff.map((line, i) => (
              <div
                key={i}
                className={`grid grid-cols-2 ${
                  line.type === "removed"
                    ? "bg-red-500/10"
                    : line.type === "added"
                    ? "bg-green-500/10"
                    : ""
                }`}
              >
                <div className="p-1 px-2 border-r whitespace-pre-wrap break-words">
                  {line.type !== "added" ? line.text : ""}
                </div>
                <div className="p-1 px-2 whitespace-pre-wrap break-words">
                  {line.type !== "removed" ? line.text : ""}
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">
          The content is identical — only metadata (name/category) or another field changed.
        </p>
      )}

      <div className="flex items-center justify-end gap-2">
        <Button variant="outline" onClick={onKeepTheirs} disabled={isSaving}>
          Keep theirs (discard my draft)
        </Button>
        <Button onClick={onKeepMine} disabled={isSaving}>
          {isSaving ? "Saving…" : "Keep mine (overwrite theirs)"}
        </Button>
      </div>
    </div>
  );
}

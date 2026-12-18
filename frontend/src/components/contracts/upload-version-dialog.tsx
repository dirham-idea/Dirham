import { useState } from "react";
import { toast } from "sonner";
import { CircleNotchIcon, UploadSimpleIcon, WarningCircleIcon } from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useUploadNewVersion } from "@/actions/hooks/use-contracts";
import { extractErrorMessage, getVersionConflict } from "@/actions/api";

// FR-PIPE-01's accepted types, mirrored from the backend's
// CONTRACT_FILE_EXTENSIONS (services/versioning.py), which has the final say.
const ACCEPT = ".pdf,.docx,.doc,.txt,.jpg,.jpeg,.png,.webp,.heic,.bmp,.tif,.tiff";

interface UploadVersionDialogProps {
  contractId: string;
  currentVersion: number;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

// FR-REV-01: the counterparty's next version goes into the same contract,
// so comments, history and the previous file stay with it.
export function UploadVersionDialog({
  contractId,
  currentVersion,
  open,
  onOpenChange,
}: UploadVersionDialogProps) {
  const [mode, setMode] = useState<"file" | "text">("file");
  const [file, setFile] = useState<File | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const mutation = useUploadNewVersion(contractId);

  const reset = () => {
    setFile(null);
    setText("");
    setError(null);
  };

  const ready = mode === "file" ? !!file : text.trim().length > 0;

  const submit = () => {
    setError(null);
    mutation.mutate(
      {
        file: mode === "file" ? file ?? undefined : undefined,
        content: mode === "text" ? text : undefined,
        expectedVersion: currentVersion,
      },
      {
        onSuccess: (result) => {
          toast.success(`Version v${result.version} uploaded`);
          reset();
          onOpenChange(false);
        },
        onError: (err) => {
          setError(
            getVersionConflict(err)
              ? "This contract changed since you opened it. Close this dialog, reload the page and upload again."
              : extractErrorMessage(err)
          );
        },
      }
    );
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next) reset();
        onOpenChange(next);
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Upload new version</DialogTitle>
          <DialogDescription>
            The new version replaces the current text and is checked again. The previous file stays
            in the Versions tab, and an earlier approval no longer applies.
          </DialogDescription>
        </DialogHeader>

        <div className="flex gap-2" role="radiogroup" aria-label="Version source">
          {(["file", "text"] as const).map((m) => (
            <Button
              key={m}
              type="button"
              role="radio"
              aria-checked={mode === m}
              variant={mode === m ? "secondary" : "outline"}
              size="sm"
              onClick={() => {
                setMode(m);
                setError(null);
              }}
            >
              {m === "file" ? "File" : "Pasted text"}
            </Button>
          ))}
        </div>

        {mode === "file" ? (
          <div className="space-y-2">
            <Label htmlFor="version-file">File</Label>
            <input
              id="version-file"
              type="file"
              accept={ACCEPT}
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="block w-full text-sm file:mr-3 file:rounded-full file:border file:bg-card file:px-3 file:py-1.5 file:text-sm file:font-medium hover:file:bg-accent"
            />
            <p className="text-xs text-muted-foreground">PDF, Word, image or text file, up to 50 MB.</p>
          </div>
        ) : (
          <div className="space-y-2">
            <Label htmlFor="version-text">Contract text</Label>
            <Textarea
              id="version-text"
              dir="auto"
              rows={8}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Article 1. …"
            />
          </div>
        )}

        {error && (
          <div className="flex items-center gap-2 p-3 rounded-lg bg-destructive/10 text-destructive text-sm" role="alert">
            <WarningCircleIcon className="size-4 shrink-0" />
            {error}
          </div>
        )}

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={mutation.isPending}>
            Cancel
          </Button>
          <Button
            onClick={submit}
            disabled={!ready || mutation.isPending}
            title={!ready ? (mode === "file" ? "Choose a file first" : "Paste the contract text first") : undefined}
          >
            {mutation.isPending ? (
              <CircleNotchIcon className="size-4 animate-spin" />
            ) : (
              <UploadSimpleIcon className="size-4" />
            )}
            {mutation.isPending ? "Uploading…" : "Upload version"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

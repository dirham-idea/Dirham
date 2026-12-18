import {
  Dialog,
  DialogTitle,
  DialogContent,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { QuestionIcon, WarningIcon } from "@phosphor-icons/react";
import { useRef, useState, type ReactNode } from "react";
import { cn } from "@/lib/utils";

export type ConfirmOptions = {
  title: string;
  description: ReactNode;
  /** The action's own verb ("Remove member"), rather than a bare "Confirm". */
  confirmLabel?: string;
  cancelLabel?: string;
  /** Red button and a warning icon, for actions that can't be undone. */
  destructive?: boolean;
};

const ConfirmDialog = ({
  isOpen,
  options,
  handleConfirm,
}: {
  isOpen: boolean;
  options: ConfirmOptions;
  handleConfirm: (value: boolean) => void;
}) => {
  const { title, description, confirmLabel = "Confirm", cancelLabel = "Cancel", destructive } = options;
  const Icon = destructive ? WarningIcon : QuestionIcon;
  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        // Esc and a click outside both mean "no": a dismissed question must
        // never run the action.
        if (!open) handleConfirm(false);
      }}
    >
      <DialogContent className="max-w-md!" showCloseButton={false}>
        <div className="flex gap-4">
          <span
            className={cn(
              "grid size-10 shrink-0 place-items-center rounded-full",
              destructive ? "bg-destructive/10 text-destructive" : "bg-primary/10 text-primary"
            )}
          >
            <Icon className="size-5" weight="bold" />
          </span>
          <div className="min-w-0 space-y-1.5 pt-1">
            <DialogTitle className="leading-snug">{title}</DialogTitle>
            <DialogDescription className="text-pretty">{description}</DialogDescription>
          </div>
        </div>
        <DialogFooter className="mt-2">
          {/* the safe answer has focus first when the action can't be undone */}
          <Button variant="outline" onClick={() => handleConfirm(false)} autoFocus={destructive}>
            {cancelLabel}
          </Button>
          <Button
            variant={destructive ? "destructive" : "default"}
            onClick={() => handleConfirm(true)}
            autoFocus={!destructive}
          >
            {confirmLabel}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

/**
 * Ask before an action runs. `confirm()` resolves true only when the
 * confirm button is pressed. Options passed to `confirm()` override the
 * defaults given here, so one hook can word several buttons differently.
 */
export const useConfirm = (defaults: ConfirmOptions = { title: "Are you sure?", description: "" }) => {
  const [isOpen, setIsOpen] = useState(false);
  const [options, setOptions] = useState<ConfirmOptions>(defaults);
  const promiseRef = useRef<((value: boolean) => void) | null>(null);

  const confirm = (overrides?: Partial<ConfirmOptions>): Promise<boolean> => {
    // asking again while a question is open answers the first one "no"
    promiseRef.current?.(false);
    setOptions({ ...defaults, ...overrides });
    setIsOpen(true);
    return new Promise<boolean>((resolve) => {
      promiseRef.current = resolve;
    });
  };

  const handleConfirm = (value: boolean) => {
    setIsOpen(false);
    promiseRef.current?.(value);
    promiseRef.current = null;
  };

  return {
    confirmDialog: <ConfirmDialog isOpen={isOpen} handleConfirm={handleConfirm} options={options} />,
    confirm,
  };
};

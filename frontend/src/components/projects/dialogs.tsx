import { CircleNotchIcon, CopyIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import type { ProjectContractRow, ProjectDashboard } from "@/actions/projects";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { ContractRowLink } from "./contract-tree";
import { formatDate, formatMDA, formatPct } from "./format";

interface OpenProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function FlaggedCddsDialog({ rows, ...props }: OpenProps & { rows: ProjectContractRow[] }) {
  return (
    <Dialog {...props}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{rows.length} CDD à corriger</DialogTitle>
          <DialogDescription>
            Le motif de ces contrats ne dit pas pourquoi l'emploi est temporaire. Ouvrez-en un pour le corriger en un clic.
          </DialogDescription>
        </DialogHeader>
        <div className="border rounded-xl divide-y overflow-hidden">
          {rows.map((row) => (
            <ContractRowLink key={row.id} row={row} />
          ))}
        </div>
      </DialogContent>
    </Dialog>
  );
}

export function AvenantsDialog({ avenants, ...props }: OpenProps & { avenants: ProjectDashboard["avenants"] }) {
  return (
    <Dialog {...props}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Modifications du contrat</DialogTitle>
          <DialogDescription>
            {formatMDA(avenants.total)} ajoutés au marché, soit {formatPct(avenants.share)} du montant initial.
          </DialogDescription>
        </DialogHeader>
        <ul className="border rounded-xl divide-y text-sm">
          {avenants.items.map((a) => (
            <li key={a.label} className="flex items-center justify-between gap-3 px-4 py-2.5">
              <div>
                <p className="font-medium">{a.label}</p>
                <p className="text-xs text-muted-foreground">Signé le {formatDate(a.date)}</p>
              </div>
              <span className="tabular-nums font-medium">{formatMDA(a.amount)}</span>
            </li>
          ))}
        </ul>
      </DialogContent>
    </Dialog>
  );
}

export function ClaimLetterDialog({
  text,
  loading,
  ...props
}: OpenProps & { text: string | undefined; loading: boolean }) {
  return (
    <Dialog {...props}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Relance de paiement</DialogTitle>
          <DialogDescription>Prête à envoyer, avec les montants calculés à ce jour.</DialogDescription>
        </DialogHeader>
        {loading || !text ? (
          <div className="flex justify-center py-10">
            <CircleNotchIcon className="size-6 animate-spin text-muted-foreground" />
          </div>
        ) : (
          <>
            <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed border rounded-xl bg-muted/30 p-4 max-h-[55vh] overflow-y-auto">
              {text}
            </pre>
            <div className="flex justify-end">
              <Button
                variant="outline"
                className="rounded-full"
                onClick={() => {
                  navigator.clipboard.writeText(text);
                  toast.success("Lettre copiée");
                }}
              >
                <CopyIcon /> Copier
              </Button>
            </div>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}

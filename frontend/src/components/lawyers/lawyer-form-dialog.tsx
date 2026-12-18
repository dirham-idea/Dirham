import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { extractErrorMessage } from "@/actions/api";
import { LANGUAGE_LABELS, WILAYAS, lawyerActions, type LawDomainOption, type Lawyer, type LawyerInput } from "@/actions/lawyers";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useConfirm } from "@/components/ui/confirm";

const EMPTY: LawyerInput = {
  full_name: "", bar: "", bar_number: "", wilaya: "", domains: [], languages: [],
  bio: "", email: "", phone: "", website: "", published: true,
};

/** A lawyer's own listing: create, edit, unpublish or remove it. */
export function LawyerFormDialog({
  open,
  onOpenChange,
  current,
  domains,
  languages,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  current: Lawyer | null;
  domains: LawDomainOption[];
  languages: string[];
}) {
  const queryClient = useQueryClient();
  const [form, setForm] = useState<LawyerInput>(EMPTY);
  useEffect(() => {
    if (!open) return;
    setForm(
      current
        ? {
            full_name: current.full_name, bar: current.bar, bar_number: current.bar_number ?? "",
            wilaya: current.wilaya, domains: current.domains, languages: current.languages,
            bio: current.bio ?? "", email: current.email ?? "", phone: current.phone ?? "",
            website: current.website ?? "", published: current.published ?? true,
          }
        : EMPTY,
    );
  }, [open, current]);

  const set = <K extends keyof LawyerInput>(key: K, value: LawyerInput[K]) => setForm((f) => ({ ...f, [key]: value }));
  const toggle = (key: "domains" | "languages", value: string) =>
    setForm((f) => ({ ...f, [key]: f[key].includes(value) ? f[key].filter((x) => x !== value) : [...f[key], value] }));

  const refresh = () => queryClient.invalidateQueries({ queryKey: ["lawyers"] });
  const save = useMutation({
    mutationFn: () =>
      lawyerActions.save({
        ...form,
        bar_number: form.bar_number || null, bio: form.bio || null, email: form.email || null,
        phone: form.phone || null, website: form.website || null,
      }),
    onSuccess: () => {
      toast.success(current ? "Your listing is updated" : "You are listed in the directory");
      void refresh();
      onOpenChange(false);
    },
    onError: (e) => toast.error(extractErrorMessage(e)),
  });
  const remove = useMutation({
    mutationFn: lawyerActions.remove,
    onSuccess: () => {
      toast.success("Your listing is removed");
      void refresh();
      onOpenChange(false);
    },
    onError: (e) => toast.error(extractErrorMessage(e)),
  });
  const { confirm, confirmDialog } = useConfirm({
    title: "Remove your listing?",
    description: "You disappear from the directory and from the law assistant's suggestions. You can list yourself again later.",
    confirmLabel: "Remove",
    cancelLabel: "Keep it",
  });

  const missing = !form.full_name.trim() || !form.bar.trim() || !form.wilaya.trim() || form.domains.length === 0;
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      {confirmDialog}
      <DialogContent className="sm:max-w-2xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{current ? "Your listing" : "List yourself as a lawyer"}</DialogTitle>
          <DialogDescription>
            People find you by area of law and wilaya, and the law assistant suggests you for questions in your areas.
            Your bar membership shows as self-declared until Derham has checked it.
          </DialogDescription>
        </DialogHeader>

        <form
          id="lawyer-form"
          className="grid gap-4 sm:grid-cols-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (!missing) save.mutate();
          }}
        >
          <Field label="Full name" required>
            <Input value={form.full_name} onChange={(e) => set("full_name", e.target.value)} placeholder="Maître …" />
          </Field>
          <Field label="Wilaya" required>
            <Input value={form.wilaya} onChange={(e) => set("wilaya", e.target.value)} list="wilayas" placeholder="Alger" />
            <datalist id="wilayas">
              {WILAYAS.map((w) => (
                <option key={w} value={w} />
              ))}
            </datalist>
          </Field>
          <Field label="Bar" required>
            <Input value={form.bar} onChange={(e) => set("bar", e.target.value)} placeholder="Barreau d'Alger" />
          </Field>
          <Field label="Bar registration number">
            <Input value={form.bar_number ?? ""} onChange={(e) => set("bar_number", e.target.value)} />
          </Field>

          <fieldset className="sm:col-span-2 space-y-2">
            <legend className="text-sm font-medium">
              Areas of law <span className="text-destructive">*</span>
            </legend>
            <div className="flex flex-wrap gap-2">
              {domains.map((d) => (
                <label key={d.slug} className="inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-sm">
                  <Checkbox checked={form.domains.includes(d.slug)} onCheckedChange={() => toggle("domains", d.slug)} />
                  {d.name_fr ?? d.name}
                </label>
              ))}
            </div>
          </fieldset>
          <fieldset className="sm:col-span-2 space-y-2">
            <legend className="text-sm font-medium">Languages</legend>
            <div className="flex flex-wrap gap-2">
              {languages.map((l) => (
                <label key={l} className="inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-sm">
                  <Checkbox checked={form.languages.includes(l)} onCheckedChange={() => toggle("languages", l)} />
                  {LANGUAGE_LABELS[l] ?? l}
                </label>
              ))}
            </div>
          </fieldset>

          <Field label="Email">
            <Input type="email" value={form.email ?? ""} onChange={(e) => set("email", e.target.value)} />
          </Field>
          <Field label="Phone">
            <Input type="tel" value={form.phone ?? ""} onChange={(e) => set("phone", e.target.value)} />
          </Field>
          <Field label="Website" className="sm:col-span-2">
            <Input type="url" value={form.website ?? ""} onChange={(e) => set("website", e.target.value)} placeholder="https://" />
          </Field>
          <Field label="About your practice" className="sm:col-span-2">
            <Textarea value={form.bio ?? ""} maxLength={600} rows={3} dir="auto" onChange={(e) => set("bio", e.target.value)} />
          </Field>
          <label className="sm:col-span-2 inline-flex items-center gap-2 text-sm">
            <Checkbox checked={form.published} onCheckedChange={(v) => set("published", v === true)} />
            Show my listing in the directory and in the law assistant
          </label>
        </form>

        <DialogFooter className="gap-2 sm:justify-between">
          {current ? (
            <Button
              variant="ghost"
              className="text-destructive"
              disabled={remove.isPending}
              onClick={async () => {
                if (await confirm()) remove.mutate();
              }}
            >
              Remove my listing
            </Button>
          ) : (
            <span />
          )}
          <Button type="submit" form="lawyer-form" className="text-zinc-950" disabled={missing || save.isPending}>
            {save.isPending ? "Saving…" : current ? "Save" : "List me"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function Field({ label, required, className, children }: { label: string; required?: boolean; className?: string; children: React.ReactNode }) {
  return (
    <div className={`space-y-1.5 ${className ?? ""}`}>
      <Label>
        {label} {required && <span className="text-destructive">*</span>}
      </Label>
      {children}
    </div>
  );
}

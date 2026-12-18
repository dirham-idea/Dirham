import { Link } from "@tanstack/react-router";
import { ArrowRightIcon, FileArrowUpIcon, NotePencilIcon, ScanIcon, type Icon as PhosphorIcon } from "@phosphor-icons/react";

interface StartAction {
  title: string;
  description: string;
  icon: PhosphorIcon;
  to: string;
  search?: Record<string, string>;
}

const actions: StartAction[] = [
  {
    title: "Upload a file",
    description: "PDF, DOCX or TXT. Derham reads it and splits it into clauses.",
    icon: FileArrowUpIcon,
    to: "/contracts/create/upload",
  },
  {
    title: "Scan a paper contract",
    description: "Photograph each page. The text is read from the images.",
    icon: ScanIcon,
    to: "/contracts/create/upload",
    search: { mode: "scan" },
  },
  {
    title: "Write a new contract",
    description: "Start from a blank page or a template, with suggestions as you type.",
    icon: NotePencilIcon,
    to: "/contracts/create/write",
  },
];

/** The three ways to start a contract; shared by the dashboard and /contracts/create. */
export function StartContractActions({ layout = "stack" }: { layout?: "stack" | "grid" }) {
  return (
    <div className={layout === "grid" ? "grid gap-4 md:grid-cols-3" : "flex flex-col gap-3"}>
      {actions.map((action) => (
        <Link
          key={action.title}
          to={action.to}
          search={action.search}
          className={`group flex gap-4 rounded-xl border bg-card p-4 transition-colors hover:border-primary/40 hover:bg-primary/5 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary ${
            layout === "grid" ? "flex-col p-6" : "items-center"
          }`}
        >
          <div className="size-11 shrink-0 rounded-xl bg-primary/10 text-primary flex items-center justify-center">
            <action.icon className="size-5" />
          </div>
          <div className="min-w-0 flex-1">
            <div className="font-semibold">{action.title}</div>
            <p className="text-sm text-muted-foreground mt-0.5 text-pretty">{action.description}</p>
          </div>
          {layout === "stack" && (
            <ArrowRightIcon className="size-4 text-muted-foreground shrink-0 transition-colors group-hover:text-primary" />
          )}
        </Link>
      ))}
    </div>
  );
}

export function UploadSection() {
  return (
    <div className="p-6 border rounded-xl shadow-island bg-card">
      <h2 className="text-lg font-semibold font-title">Start a contract</h2>
      <p className="text-sm text-muted-foreground mt-1 mb-5">
        Every contract is checked against your policies and Algerian law once it is in.
      </p>
      <StartContractActions />
    </div>
  );
}

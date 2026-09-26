import { Link } from "@tanstack/react-router";
import { ArrowRight, FileUp, NotebookPen, ScanText } from "lucide-react";
import type { ComponentType } from "react";

interface UploadAction {
  title: string;
  description: string;
  icon: ComponentType<{ className?: string; strokeWidth?: number }>;
  to: string;
  search?: Record<string, string>;
}

const actions: UploadAction[] = [
  {
    title: "Upload Document",
    description: "Drop in a PDF, DOCX or TXT file and let AI read it for you.",
    icon: FileUp,
    to: "/contracts/create/upload",
  },
  {
    title: "Scan Document",
    description: "Snap a photo of a paper contract — we'll OCR and extract it.",
    icon: ScanText,
    to: "/contracts/create/upload",
    search: { mode: "scan" },
  },
  {
    title: "Write From Scratch",
    description: "Start with a blank contract and draft it clause by clause.",
    icon: NotebookPen,
    to: "/contracts/create/write",
  },
];

export function UploadSection() {
  return (
    <div className="p-6 border rounded-xl shadow-island bg-card h-full flex flex-col">
      <div className="flex items-center justify-between gap-4 mb-5">
        <div>
          <h1 className="text-xl font-bold font-title mb-1">
            Upload a new contract
          </h1>
          <p className="text-sm text-muted-foreground">
            Get started by uploading, scanning, or writing a new contract.
          </p>
        </div>
        <span className="hidden sm:inline-block shrink-0 text-xs font-medium text-primary bg-primary/10 rounded-full px-3 py-1.5">
          AI-powered analysis
        </span>
      </div>

      <div className="flex-1 flex flex-col gap-4">
        {actions.map((action) => (
          <Link
            key={action.title}
            to={action.to}
            search={action.search}
            className="group relative flex-1 flex items-center gap-5 px-6 rounded-xl border bg-muted/20 hover:bg-primary/5 hover:border-primary/40 transition-colors overflow-hidden"
          >
            <div className="size-16 shrink-0 rounded-2xl bg-primary/10 text-primary flex items-center justify-center group-hover:bg-primary group-hover:text-white transition-colors">
              <action.icon className="size-7" strokeWidth={1.75} />
            </div>
            <div className="min-w-0 flex-1">
              <div className="font-semibold text-base">{action.title}</div>
              <p className="text-sm text-muted-foreground mt-0.5">
                {action.description}
              </p>
            </div>
            <ArrowRight className="size-5 text-muted-foreground shrink-0 group-hover:text-primary group-hover:translate-x-1 transition-all" />
          </Link>
        ))}
      </div>
    </div>
  );
}

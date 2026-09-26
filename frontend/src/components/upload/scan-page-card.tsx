import { useSortable } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { GripVertical, X } from "lucide-react";
import { cn } from "@/lib/utils";

export interface ScanPage {
  id: string;
  file: File;
  previewUrl: string;
  width?: number;
  height?: number;
  orientation?: "landscape" | "portrait";
}

interface ScanPageCardProps {
  page: ScanPage;
  index: number;
  wide: boolean;
  onRemove: (id: string) => void;
}

export function ScanPageCard({ page, index, wide, onRemove }: ScanPageCardProps) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } =
    useSortable({ id: page.id });

  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
    aspectRatio:
      page.width && page.height ? `${page.width} / ${page.height}` : "3 / 4",
  };

  return (
    <div
      ref={setNodeRef}
      style={style}
      className={cn(
        "group relative rounded-xl border bg-card shadow-island overflow-hidden touch-none",
        wide && "w-full max-w-2xl mx-auto",
        isDragging && "opacity-50 z-10 ring-2 ring-primary"
      )}
    >
      <img
        src={page.previewUrl}
        alt={`Page ${index + 1}`}
        className="w-full h-full object-cover pointer-events-none"
        draggable={false}
      />

      <div className="absolute top-2 left-2 size-6 rounded-full bg-black/60 text-white text-xs font-medium flex items-center justify-center">
        {index + 1}
      </div>

      <button
        type="button"
        onClick={() => onRemove(page.id)}
        className="absolute top-2 right-2 size-6 rounded-full bg-black/60 text-white flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity"
      >
        <X className="size-3.5" />
      </button>

      <button
        type="button"
        {...attributes}
        {...listeners}
        className="absolute bottom-2 inset-x-2 h-7 rounded-full bg-black/60 text-white flex items-center justify-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity cursor-grab active:cursor-grabbing"
      >
        <GripVertical className="size-3.5" />
        <span className="text-[11px] font-medium">Drag to reorder</span>
      </button>
    </div>
  );
}

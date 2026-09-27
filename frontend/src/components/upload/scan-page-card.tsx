import { useDraggable, useDroppable } from "@dnd-kit/core";
import { useSortable } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { DotsSixVerticalIcon, StackIcon, XIcon } from "@phosphor-icons/react";
import { cn } from "@/lib/utils";

export interface ScanPage {
  id: string;
  file: File;
  previewUrl: string;
  width?: number;
  height?: number;
  orientation?: "landscape" | "portrait";
}

export interface PageGroup {
  id: string;
  images: ScanPage[];
}

/** A dedicated "combine" drag id namespace, distinct from a group's sortable id. */
export const combineDragId = (groupId: string) => `combine:${groupId}`;
export const combineDropId = (groupId: string) => `combine-target:${groupId}`;

interface ScanPageCardProps {
  group: PageGroup;
  index: number;
  onRemoveGroup: (id: string) => void;
  onSplitOutImage: (groupId: string, imageId: string) => void;
}

export function ScanPageCard({
  group,
  index,
  onRemoveGroup,
  onSplitOutImage,
}: ScanPageCardProps) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } =
    useSortable({ id: group.id });

  const { setNodeRef: setCombineDragRef, listeners: combineListeners } = useDraggable({
    id: combineDragId(group.id),
  });
  const { setNodeRef: setCombineDropRef, isOver } = useDroppable({
    id: combineDropId(group.id),
  });

  const first = group.images[0];
  const isMulti = group.images.length > 1;
  const allLandscape =
    isMulti && group.images.every((img) => (img.width ?? 0) >= (img.height ?? 0));

  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
    aspectRatio:
      !isMulti && first.width && first.height
        ? `${first.width} / ${first.height}`
        : "3 / 4",
  };

  return (
    <div
      ref={(node) => {
        setNodeRef(node);
        setCombineDropRef(node);
      }}
      style={style}
      className={cn(
        "group relative shrink-0 h-72 rounded-xl border bg-card shadow-island overflow-hidden touch-none",
        isDragging && "opacity-50 z-10 ring-2 ring-primary",
        isOver && "ring-2 ring-primary ring-offset-2 ring-offset-background"
      )}
    >
      {isMulti ? (
        <div
          className={cn(
            "flex w-full h-full gap-0.5 bg-border",
            allLandscape ? "flex-col" : "flex-row"
          )}
        >
          {group.images.map((img) => (
            <div key={img.id} className="relative bg-card flex-1 min-h-0 min-w-0">
              <img
                src={img.previewUrl}
                alt="Page fragment"
                className="w-full h-full object-contain pointer-events-none"
                draggable={false}
              />
              <button
                type="button"
                onClick={() => onSplitOutImage(group.id, img.id)}
                title="Split back into its own page"
                className="absolute top-1 right-1 size-5 rounded-full bg-black/60 text-white flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity"
              >
                <XIcon className="size-3" />
              </button>
            </div>
          ))}
        </div>
      ) : (
        <img
          src={first.previewUrl}
          alt={`Page ${index + 1}`}
          className="w-full h-full object-cover pointer-events-none"
          draggable={false}
        />
      )}

      <div className="absolute top-2 left-2 size-6 rounded-full bg-black/60 text-white text-xs font-medium flex items-center justify-center">
        {index + 1}
      </div>

      {isMulti && (
        <div className="absolute top-2 left-9 h-6 px-2 rounded-full bg-black/60 text-white text-[11px] font-medium flex items-center pointer-events-none">
          {group.images.length} photos → 1 page
        </div>
      )}

      <button
        type="button"
        onClick={() => onRemoveGroup(group.id)}
        className="absolute top-2 right-2 size-6 rounded-full bg-black/60 text-white flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity"
      >
        <XIcon className="size-3.5" />
      </button>

      <div className="absolute bottom-2 inset-x-2 flex items-center justify-between gap-2 opacity-0 group-hover:opacity-100 transition-opacity">
        <button
          type="button"
          {...attributes}
          {...listeners}
          className="h-7 flex-1 rounded-full bg-black/60 text-white flex items-center justify-center gap-1 cursor-grab active:cursor-grabbing"
        >
          <DotsSixVerticalIcon className="size-3.5" />
          <span className="text-[11px] font-medium">Reorder</span>
        </button>
        <button
          ref={setCombineDragRef}
          type="button"
          {...combineListeners}
          title="Drag onto another page to combine them into one page"
          className="h-7 px-2.5 rounded-full bg-primary text-primary-foreground flex items-center justify-center gap-1 cursor-grab active:cursor-grabbing"
        >
          <StackIcon className="size-3.5" />
          <span className="text-[11px] font-medium">Combine</span>
        </button>
      </div>

      {isOver && (
        <div className="absolute inset-0 flex items-center justify-center bg-primary/20 pointer-events-none">
          <span className="px-3 py-1.5 rounded-full bg-primary text-primary-foreground text-xs font-medium shadow-island">
            Combine here
          </span>
        </div>
      )}
    </div>
  );
}

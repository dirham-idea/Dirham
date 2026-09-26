import { useEffect, useRef, useState } from "react";
import { motion } from "motion/react";
import { Camera, FileImage, Loader2, ScanText } from "lucide-react";
import {
  DndContext,
  closestCenter,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  type CollisionDetection,
  type DragEndEvent,
} from "@dnd-kit/core";
import {
  SortableContext,
  arrayMove,
  rectSortingStrategy,
  sortableKeyboardCoordinates,
} from "@dnd-kit/sortable";
import { Button } from "@/components/ui/button";
import { buildPdfFromImageGroups } from "@/lib/build-pdf-from-images";
import { cn } from "@/lib/utils";
import { ScanPageCard, type PageGroup, type ScanPage } from "./scan-page-card";

type Orientation = "landscape" | "portrait";

/** Reads a page image's natural dimensions so we can lay it out the way it was actually captured. */
function readImageOrientation(
  file: File
): Promise<{ width: number; height: number; orientation: Orientation }> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    const url = URL.createObjectURL(file);
    img.onload = () => {
      const { naturalWidth: width, naturalHeight: height } = img;
      URL.revokeObjectURL(url);
      resolve({ width, height, orientation: width >= height ? "landscape" : "portrait" });
    };
    img.onerror = (e) => {
      URL.revokeObjectURL(url);
      reject(e);
    };
    img.src = url;
  });
}

/**
 * "Reorder" drags (plain group ids) and "combine" drags (`combine:<id>`) share
 * one DndContext but must never resolve to each other's drop targets, or
 * dropping a reorder-grab could accidentally merge two pages. Each drag only
 * ever considers droppables in its own namespace.
 */
const collisionDetection: CollisionDetection = (args) => {
  const activeId = String(args.active.id);
  const isCombineDrag = activeId.startsWith("combine:");
  const filtered = args.droppableContainers.filter((container) => {
    const isCombineTarget = String(container.id).startsWith("combine-target:");
    return isCombineDrag ? isCombineTarget : !isCombineTarget;
  });
  return closestCenter({ ...args, droppableContainers: filtered });
};

interface ScanDocumentPagesProps {
  /** Called once the user confirms their pages; receives one combined multi-page PDF. */
  onReady: (pdfFile: File) => void;
  /** Open the camera capture input as soon as this mounts (e.g. arrived via a "Scan Document" shortcut). */
  autoOpenCamera?: boolean;
}

export default function ScanDocumentPages({
  onReady,
  autoOpenCamera = false,
}: ScanDocumentPagesProps) {
  const [groups, setGroups] = useState<PageGroup[]>([]);
  const [isBuilding, setIsBuilding] = useState(false);
  const cameraInputRef = useRef<HTMLInputElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates })
  );

  useEffect(() => {
    if (autoOpenCamera) {
      cameraInputRef.current?.click();
    }
    // Only ever auto-open once, right after arriving via the scan shortcut.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    // Revoke object URLs on unmount to avoid leaking memory.
    return () => {
      groups.forEach((group) =>
        group.images.forEach((image) => URL.revokeObjectURL(image.previewUrl))
      );
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const addFiles = (files: FileList | null) => {
    if (!files || files.length === 0) return;

    const newImages: ScanPage[] = Array.from(files).map((file) => ({
      id: `${file.name}-${file.size}-${Math.random().toString(36).slice(2)}`,
      file,
      previewUrl: URL.createObjectURL(file),
    }));
    const newGroups: PageGroup[] = newImages.map((image) => ({
      id: `group-${image.id}`,
      images: [image],
    }));
    setGroups((prev) => [...prev, ...newGroups]);

    newImages.forEach((newImage) => {
      readImageOrientation(newImage.file)
        .then(({ width, height, orientation }) => {
          setGroups((prev) =>
            prev.map((group) => ({
              ...group,
              images: group.images.map((image) =>
                image.id === newImage.id
                  ? { ...image, width, height, orientation }
                  : image
              ),
            }))
          );
        })
        .catch(() => {
          // Couldn't read dimensions (unsupported format, etc.) — keep the default portrait card.
        });
    });
  };

  const removeGroup = (groupId: string) => {
    setGroups((prev) => {
      const target = prev.find((g) => g.id === groupId);
      target?.images.forEach((image) => URL.revokeObjectURL(image.previewUrl));
      return prev.filter((g) => g.id !== groupId);
    });
  };

  const splitOutImage = (groupId: string, imageId: string) => {
    setGroups((prev) => {
      const groupIndex = prev.findIndex((g) => g.id === groupId);
      if (groupIndex === -1) return prev;

      const group = prev[groupIndex];
      const image = group.images.find((im) => im.id === imageId);
      if (!image) return prev;

      const remaining = group.images.filter((im) => im.id !== imageId);
      const next = [...prev];
      next[groupIndex] = { ...group, images: remaining };
      next.splice(groupIndex + 1, 0, {
        id: `group-${image.id}-split-${Math.random().toString(36).slice(2)}`,
        images: [image],
      });
      return next;
    });
  };

  const handleDragEnd = (event: DragEndEvent) => {
    const { active, over } = event;
    if (!over) return;

    const activeId = String(active.id);
    const overId = String(over.id);

    if (activeId.startsWith("combine:")) {
      const sourceGroupId = activeId.slice("combine:".length);
      const targetGroupId = overId.startsWith("combine-target:")
        ? overId.slice("combine-target:".length)
        : null;
      if (!targetGroupId || sourceGroupId === targetGroupId) return;

      setGroups((prev) => {
        const source = prev.find((g) => g.id === sourceGroupId);
        if (!source) return prev;
        return prev
          .filter((g) => g.id !== sourceGroupId)
          .map((g) =>
            g.id === targetGroupId
              ? { ...g, images: [...g.images, ...source.images] }
              : g
          );
      });
      return;
    }

    if (activeId === overId) return;
    setGroups((prev) => {
      const oldIndex = prev.findIndex((g) => g.id === activeId);
      const newIndex = prev.findIndex((g) => g.id === overId);
      if (oldIndex === -1 || newIndex === -1) return prev;
      return arrayMove(prev, oldIndex, newIndex);
    });
  };

  // Once we know every captured page's orientation, lay the whole set out the
  // way it was actually shot: a landscape document reads better as two wide
  // pages side by side (like an open book spread) that wrap to a new row as
  // more pages come in, than squeezed into a portrait-shaped grid cell; a
  // portrait document reads naturally as a multi-column "book" grid.
  const allImages = groups.flatMap((g) => g.images);
  const knownOrientations = allImages
    .map((p) => p.orientation)
    .filter((o): o is Orientation => o !== undefined);
  const isLandscapeDoc =
    knownOrientations.length > 0 && knownOrientations.every((o) => o === "landscape");

  const gridClassName = isLandscapeDoc
    ? "grid grid-cols-1 sm:grid-cols-2 gap-4 max-w-4xl mx-auto"
    : "grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-4";

  const handleProcess = async () => {
    if (groups.length === 0) return;
    setIsBuilding(true);
    try {
      const pdfFile = await buildPdfFromImageGroups(
        groups.map((g) => g.images.map((im) => im.file))
      );
      onReady(pdfFile);
    } finally {
      setIsBuilding(false);
    }
  };

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.3 }}
      className="space-y-6"
    >
      <div>
        <h2 className="text-2xl font-title font-bold mb-2">
          Scan your document
        </h2>
        <p className="text-muted-foreground">
          Add each page by taking a photo or choosing an image. Drag a page's{" "}
          <span className="font-medium text-foreground">Combine</span> handle
          onto another page if two photos belong on the same page. We'll turn
          the rest into one document and read it with OCR.
        </p>
      </div>

      <input
        ref={cameraInputRef}
        type="file"
        accept="image/*"
        capture="environment"
        className="hidden"
        onChange={(e) => {
          addFiles(e.target.files);
          e.target.value = "";
        }}
      />
      <input
        ref={fileInputRef}
        type="file"
        accept="image/*"
        multiple
        className="hidden"
        onChange={(e) => {
          addFiles(e.target.files);
          e.target.value = "";
        }}
      />

      <DndContext
        sensors={sensors}
        collisionDetection={collisionDetection}
        onDragEnd={handleDragEnd}
      >
        <SortableContext items={groups.map((g) => g.id)} strategy={rectSortingStrategy}>
          <div className={gridClassName}>
            {groups.map((group, index) => (
              <ScanPageCard
                key={group.id}
                group={group}
                index={index}
                wide={isLandscapeDoc}
                onRemoveGroup={removeGroup}
                onSplitOutImage={splitOutImage}
              />
            ))}

            <div
              className={cn(
                "rounded-xl border-2 border-dashed border-border hover:border-primary/50 transition-colors flex flex-col items-center justify-center gap-4 p-4 text-center",
                isLandscapeDoc
                  ? "aspect-[16/10] w-full max-w-2xl mx-auto"
                  : "aspect-[3/4]"
              )}
            >
              <button
                type="button"
                onClick={() => cameraInputRef.current?.click()}
                className="flex flex-col items-center gap-1.5 text-sm font-medium text-primary hover:text-primary/80 transition-colors"
              >
                <span className="size-11 rounded-full bg-primary/10 flex items-center justify-center">
                  <Camera className="size-5" />
                </span>
                Take Photo
              </button>
              <span className="text-xs text-muted-foreground">or</span>
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="flex flex-col items-center gap-1.5 text-sm font-medium text-muted-foreground hover:text-foreground transition-colors"
              >
                <span className="size-11 rounded-full bg-muted flex items-center justify-center">
                  <FileImage className="size-5" />
                </span>
                Choose File
              </button>
            </div>
          </div>
        </SortableContext>
      </DndContext>

      <div className="flex items-center justify-between pt-4 border-t">
        <p className="text-sm text-muted-foreground">
          {groups.length === 0
            ? "No pages yet"
            : `${groups.length} page${groups.length > 1 ? "s" : ""} added`}
        </p>
        <Button
          size="lg"
          disabled={groups.length === 0 || isBuilding}
          onClick={handleProcess}
        >
          {isBuilding ? (
            <>
              <Loader2 className="size-4 animate-spin" />
              Preparing...
            </>
          ) : (
            <>
              <ScanText className="size-4" />
              Process {groups.length > 0 ? `${groups.length} ` : ""}
              Page{groups.length === 1 ? "" : "s"}
            </>
          )}
        </Button>
      </div>
    </motion.div>
  );
}

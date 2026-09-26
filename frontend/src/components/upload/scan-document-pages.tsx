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
  type DragEndEvent,
} from "@dnd-kit/core";
import {
  SortableContext,
  arrayMove,
  rectSortingStrategy,
  sortableKeyboardCoordinates,
} from "@dnd-kit/sortable";
import { Button } from "@/components/ui/button";
import { buildPdfFromImages } from "@/lib/build-pdf-from-images";
import { cn } from "@/lib/utils";
import { ScanPageCard, type ScanPage } from "./scan-page-card";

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
  const [pages, setPages] = useState<ScanPage[]>([]);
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
      pages.forEach((page) => URL.revokeObjectURL(page.previewUrl));
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const addFiles = (files: FileList | null) => {
    if (!files || files.length === 0) return;
    const newPages: ScanPage[] = Array.from(files).map((file) => ({
      id: `${file.name}-${file.size}-${Math.random().toString(36).slice(2)}`,
      file,
      previewUrl: URL.createObjectURL(file),
    }));
    setPages((prev) => [...prev, ...newPages]);

    newPages.forEach((newPage) => {
      readImageOrientation(newPage.file)
        .then(({ width, height, orientation }) => {
          setPages((prev) =>
            prev.map((p) =>
              p.id === newPage.id ? { ...p, width, height, orientation } : p
            )
          );
        })
        .catch(() => {
          // Couldn't read dimensions (unsupported format, etc.) — keep the default portrait card.
        });
    });
  };

  const removePage = (id: string) => {
    setPages((prev) => {
      const target = prev.find((p) => p.id === id);
      if (target) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((p) => p.id !== id);
    });
  };

  const handleDragEnd = (event: DragEndEvent) => {
    const { active, over } = event;
    if (!over || active.id === over.id) return;

    setPages((prev) => {
      const oldIndex = prev.findIndex((p) => p.id === active.id);
      const newIndex = prev.findIndex((p) => p.id === over.id);
      if (oldIndex === -1 || newIndex === -1) return prev;
      return arrayMove(prev, oldIndex, newIndex);
    });
  };

  // Once we know every captured page's orientation, lay the whole set out the
  // way it was actually shot: a landscape document reads better as two wide
  // pages side by side (like an open book spread) that wrap to a new row as
  // more pages come in, than squeezed into a portrait-shaped grid cell; a
  // portrait document reads naturally as a multi-column "book" grid.
  const knownOrientations = pages
    .map((p) => p.orientation)
    .filter((o): o is Orientation => o !== undefined);
  const isLandscapeDoc =
    knownOrientations.length > 0 && knownOrientations.every((o) => o === "landscape");

  const gridClassName = isLandscapeDoc
    ? "grid grid-cols-1 sm:grid-cols-2 gap-4 max-w-4xl mx-auto"
    : "grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-4";

  const handleProcess = async () => {
    if (pages.length === 0) return;
    setIsBuilding(true);
    try {
      const pdfFile = await buildPdfFromImages(pages.map((p) => p.file));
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
          Add each page by taking a photo or choosing an image. We'll combine
          them into one document and read it with OCR.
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
        collisionDetection={closestCenter}
        onDragEnd={handleDragEnd}
      >
        <SortableContext items={pages.map((p) => p.id)} strategy={rectSortingStrategy}>
          <div className={gridClassName}>
            {pages.map((page, index) => (
              <ScanPageCard
                key={page.id}
                page={page}
                index={index}
                wide={isLandscapeDoc}
                onRemove={removePage}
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
          {pages.length === 0
            ? "No pages yet"
            : `${pages.length} page${pages.length > 1 ? "s" : ""} added`}
        </p>
        <Button
          size="lg"
          disabled={pages.length === 0 || isBuilding}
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
              Process {pages.length > 0 ? `${pages.length} ` : ""}
              Page{pages.length === 1 ? "" : "s"}
            </>
          )}
        </Button>
      </div>
    </motion.div>
  );
}

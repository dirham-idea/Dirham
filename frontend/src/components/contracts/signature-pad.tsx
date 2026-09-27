import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

interface SignaturePadProps {
  defaultName: string;
  // Called with the current signature as a PNG data URL, or null while
  // there's nothing captured yet (draw mode with no strokes, or an empty
  // typed name) — the caller gates its own "Sign" action on this.
  onChange: (dataUrl: string | null) => void;
}

const CANVAS_WIDTH = 400;
const CANVAS_HEIGHT = 120;

export function SignaturePad({ defaultName, onChange }: SignaturePadProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const drawingRef = useRef(false);
  const [mode, setMode] = useState<"draw" | "type">("draw");
  const [typedText, setTypedText] = useState(defaultName);
  const [hasDrawn, setHasDrawn] = useState(false);

  const emitChange = (empty: boolean) => {
    const canvas = canvasRef.current;
    onChange(!canvas || empty ? null : canvas.toDataURL("image/png"));
  };

  const clearCanvas = () => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    ctx?.clearRect(0, 0, CANVAS_WIDTH, CANVAS_HEIGHT);
  };

  const clearAndReset = () => {
    clearCanvas();
    setHasDrawn(false);
    emitChange(true);
  };

  // Typed mode renders straight to the same canvas the draw mode uses, so
  // capture works identically either way — the backend only ever sees a
  // PNG, never "was this drawn or typed".
  useEffect(() => {
    if (mode !== "type") return;
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    ctx.clearRect(0, 0, CANVAS_WIDTH, CANVAS_HEIGHT);
    if (typedText.trim()) {
      ctx.font = "42px 'Brush Script MT', cursive";
      ctx.fillStyle = "#111827";
      ctx.textBaseline = "middle";
      ctx.fillText(typedText.trim(), 24, CANVAS_HEIGHT / 2);
    }
    emitChange(!typedText.trim());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, typedText]);

  const getPoint = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const rect = canvasRef.current!.getBoundingClientRect();
    return { x: e.clientX - rect.left, y: e.clientY - rect.top };
  };

  const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (mode !== "draw") return;
    drawingRef.current = true;
    const ctx = canvasRef.current!.getContext("2d")!;
    const { x, y } = getPoint(e);
    ctx.beginPath();
    ctx.moveTo(x, y);
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!drawingRef.current || mode !== "draw") return;
    const ctx = canvasRef.current!.getContext("2d")!;
    const { x, y } = getPoint(e);
    ctx.lineWidth = 2;
    ctx.lineCap = "round";
    ctx.strokeStyle = "#111827";
    ctx.lineTo(x, y);
    ctx.stroke();
    setHasDrawn(true);
    emitChange(false);
  };

  const handlePointerUp = () => {
    drawingRef.current = false;
  };

  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <Button
          type="button"
          size="sm"
          variant={mode === "draw" ? "default" : "outline"}
          onClick={() => {
            setMode("draw");
            clearAndReset();
          }}
        >
          Draw
        </Button>
        <Button
          type="button"
          size="sm"
          variant={mode === "type" ? "default" : "outline"}
          onClick={() => setMode("type")}
        >
          Type
        </Button>
      </div>

      {mode === "type" && (
        <Input
          value={typedText}
          onChange={(e) => setTypedText(e.target.value)}
          placeholder="Type your name"
          autoFocus
        />
      )}

      <canvas
        ref={canvasRef}
        width={CANVAS_WIDTH}
        height={CANVAS_HEIGHT}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerLeave={handlePointerUp}
        className="w-full border rounded-lg bg-white touch-none"
      />

      {mode === "draw" && (
        <Button type="button" size="sm" variant="ghost" onClick={clearAndReset} disabled={!hasDrawn}>
          Clear
        </Button>
      )}
    </div>
  );
}

import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowSquareOutIcon,
  CaretLeftIcon,
  CaretRightIcon,
  CircleNotchIcon,
  FileTextIcon,
  MagnifyingGlassMinusIcon,
  MagnifyingGlassPlusIcon,
  WarningCircleIcon,
} from "@phosphor-icons/react";
import { fetchJoPage, joLinkPage } from "@/actions/law-pages";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

interface JoPageViewerProps {
  /** The JO PDF link of the cited wording, with its `#page=`. */
  url: string;
  /** Words to highlight on the page (the citation's quote). */
  quote?: string | null;
  title: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

/** The real Journal Officiel page, as the JO printed it (FR-LAW-18): the
 * backend renders the issue's own PDF and highlights the quote, so a reader
 * checks the citation against the official document, not our copy of it. */
export function JoPageViewer({ url, quote, title, open, onOpenChange }: JoPageViewerProps) {
  const cited = joLinkPage(url);
  const [page, setPage] = useState(cited);
  const [zoomed, setZoomed] = useState(false);
  useEffect(() => {
    if (open) setPage(cited);
  }, [open, cited]);

  // Only the cited page gets the highlight; its neighbours are for context.
  const q = page === cited ? quote : null;
  const { data, error, isLoading } = useQuery({
    queryKey: ["jo-page", url.replace(/#.*$/, ""), page, q ?? ""],
    queryFn: () => fetchJoPage(url, page, q),
    enabled: open,
    staleTime: Infinity,
    retry: 1,
  });

  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    if (!data) return setSrc(null);
    const objectUrl = URL.createObjectURL(data.blob);
    setSrc(objectUrl);
    return () => URL.revokeObjectURL(objectUrl);
  }, [data]);

  const pdfLink = `${url.replace(/#.*$/, "")}#page=${page}`;
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-4xl max-h-[92vh] flex flex-col gap-3">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <FileTextIcon className="size-5 text-orange-700" aria-hidden />
            {title}
          </DialogTitle>
          <DialogDescription>
            Page {page}
            {data?.pages ? ` of ${data.pages}` : ""} of the Journal Officiel, as published on joradp.dz.
            {page === cited && quote && data && (
              data.quoteFound ? " The quoted words are highlighted." : " The quote could not be located on this page's text; read it on the page."
            )}
          </DialogDescription>
        </DialogHeader>

        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1">
            <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)} aria-label="Previous page">
              <CaretLeftIcon className="size-4" />
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={!!data?.pages && page >= data.pages}
              onClick={() => setPage((p) => p + 1)}
              aria-label="Next page"
            >
              <CaretRightIcon className="size-4" />
            </Button>
            {page !== cited && (
              <Button variant="ghost" size="sm" onClick={() => setPage(cited)}>
                Back to the cited page
              </Button>
            )}
          </div>
          <div className="flex items-center gap-1">
            <Button variant="outline" size="sm" onClick={() => setZoomed((z) => !z)} aria-label={zoomed ? "Fit to width" : "Zoom in"}>
              {zoomed ? <MagnifyingGlassMinusIcon className="size-4" /> : <MagnifyingGlassPlusIcon className="size-4" />}
            </Button>
            <a
              href={pdfLink}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 px-2 text-xs font-medium text-primary hover:underline"
            >
              Open the PDF
              <ArrowSquareOutIcon className="size-3.5" aria-hidden />
            </a>
          </div>
        </div>

        <div className="min-h-[60vh] flex-1 overflow-auto rounded-lg border bg-muted/40">
          {isLoading && (
            <div className="flex h-[60vh] flex-col items-center justify-center gap-2 text-sm text-muted-foreground">
              <CircleNotchIcon className="size-6 animate-spin" aria-hidden />
              Fetching the page from the Journal Officiel…
            </div>
          )}
          {error && (
            <div className="flex h-[60vh] flex-col items-center justify-center gap-2 px-6 text-center text-sm text-destructive">
              <WarningCircleIcon className="size-6" aria-hidden />
              {(error as Error).message}
              <a href={pdfLink} target="_blank" rel="noreferrer" className="text-xs text-primary hover:underline">
                Open the PDF on joradp.dz instead
              </a>
            </div>
          )}
          {src && (
            <img
              src={src}
              alt={`Journal Officiel, page ${page}`}
              className={zoomed ? "max-w-none w-[180%]" : "w-full"}
            />
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}

/** A button that opens the real page of a citation. */
export function ViewJoPageButton({ url, quote, title }: { url?: string | null; quote?: string | null; title: string }) {
  const [open, setOpen] = useState(false);
  if (!url || !/^https:\/\/(www\.)?joradp\.dz\//.test(url)) return null;
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="inline-flex items-center gap-1 text-[11px] font-medium text-primary hover:underline"
      >
        <FileTextIcon className="size-3" aria-hidden />
        View the page
      </button>
      <JoPageViewer url={url} quote={quote} title={title} open={open} onOpenChange={setOpen} />
    </>
  );
}

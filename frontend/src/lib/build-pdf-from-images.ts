import { PDFDocument } from "pdf-lib";

/**
 * Combines a set of page images (in order) into a single multi-page PDF.
 *
 * We do this client-side so scanned pages ride the existing single-file
 * upload + OCR pipeline unchanged: the backend already OCRs multi-page PDFs
 * page-by-page (see DocumentExtractor._ocr_pdf), so a "scanned document" is
 * just a PDF whose pages happen to come from photos instead of a printer.
 */
export async function buildPdfFromImages(
  images: File[],
  fileName = "scanned-document.pdf"
): Promise<File> {
  const pdfDoc = await PDFDocument.create();

  for (const image of images) {
    const bytes = await image.arrayBuffer();
    const isPng = image.type === "image/png";
    const embedded = isPng
      ? await pdfDoc.embedPng(bytes)
      : await pdfDoc.embedJpg(await toJpegBytes(image, bytes));

    const page = pdfDoc.addPage([embedded.width, embedded.height]);
    page.drawImage(embedded, {
      x: 0,
      y: 0,
      width: embedded.width,
      height: embedded.height,
    });
  }

  const pdfBytes = await pdfDoc.save();
  return new File([pdfBytes as BlobPart], fileName, { type: "application/pdf" });
}

/**
 * pdf-lib only embeds PNG/JPEG directly. Anything else (webp, heic, etc.)
 * gets re-encoded to JPEG via a canvas before embedding.
 */
async function toJpegBytes(file: File, bytes: ArrayBuffer): Promise<ArrayBuffer> {
  if (file.type === "image/jpeg" || file.type === "image/jpg") {
    return bytes;
  }

  const blob = new Blob([bytes], { type: file.type });
  const bitmap = await createImageBitmap(blob);

  const canvas = document.createElement("canvas");
  canvas.width = bitmap.width;
  canvas.height = bitmap.height;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas 2D context unavailable");
  ctx.drawImage(bitmap, 0, 0);

  const jpegBlob: Blob = await new Promise((resolve, reject) => {
    canvas.toBlob(
      (result) => (result ? resolve(result) : reject(new Error("Failed to encode JPEG"))),
      "image/jpeg",
      0.92
    );
  });

  return jpegBlob.arrayBuffer();
}

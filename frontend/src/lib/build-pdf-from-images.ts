import { PDFDocument, type PDFImage } from "pdf-lib";

/**
 * Combines groups of page images into a single multi-page PDF — one PDF page
 * per group. A group with more than one image (the user dragged photos
 * together to combine them) gets all of its images composited onto that one
 * page; a single-image group is just that image at its own size.
 *
 * The composite direction follows how the photos were actually shot: when
 * every image in the group is landscape, they're placed side by side (a
 * landscape photo is usually one half of a wide spread); otherwise they're
 * stacked vertically (the common case — one portrait photo per section of a
 * tall page).
 *
 * We do this client-side so scanned pages ride the existing single-file
 * upload + OCR pipeline unchanged: the backend already OCRs multi-page PDFs
 * page-by-page (see DocumentExtractor._ocr_pdf), so a "scanned document" is
 * just a PDF whose pages happen to come from photos instead of a printer.
 */
export async function buildPdfFromImageGroups(
  groups: File[][],
  fileName = "scanned-document.pdf"
): Promise<File> {
  const pdfDoc = await PDFDocument.create();

  for (const group of groups) {
    const embedded: PDFImage[] = [];
    for (const image of group) {
      const bytes = await image.arrayBuffer();
      const isPng = image.type === "image/png";
      embedded.push(
        isPng
          ? await pdfDoc.embedPng(bytes)
          : await pdfDoc.embedJpg(await toJpegBytes(image, bytes))
      );
    }

    const allLandscape = embedded.every((img) => img.width >= img.height);
    if (allLandscape) {
      composeSideBySide(pdfDoc, embedded);
    } else {
      composeStacked(pdfDoc, embedded);
    }
  }

  const pdfBytes = await pdfDoc.save();
  return new File([pdfBytes as BlobPart], fileName, { type: "application/pdf" });
}

/** Stacks images vertically, each scaled to a common width. */
function composeStacked(pdfDoc: PDFDocument, embedded: PDFImage[]) {
  const pageWidth = Math.max(...embedded.map((img) => img.width));
  const scaledHeights = embedded.map(
    (img) => img.height * (pageWidth / img.width)
  );
  const pageHeight = scaledHeights.reduce((sum, h) => sum + h, 0);

  const page = pdfDoc.addPage([pageWidth, pageHeight]);

  let yFromTop = 0;
  embedded.forEach((img, i) => {
    const height = scaledHeights[i];
    page.drawImage(img, {
      x: 0,
      y: pageHeight - yFromTop - height,
      width: pageWidth,
      height,
    });
    yFromTop += height;
  });

  return page;
}

/** Places images side by side, each scaled to a common height. */
function composeSideBySide(pdfDoc: PDFDocument, embedded: PDFImage[]) {
  const pageHeight = Math.max(...embedded.map((img) => img.height));
  const scaledWidths = embedded.map(
    (img) => img.width * (pageHeight / img.height)
  );
  const pageWidth = scaledWidths.reduce((sum, w) => sum + w, 0);

  const page = pdfDoc.addPage([pageWidth, pageHeight]);

  let xFromLeft = 0;
  embedded.forEach((img, i) => {
    const width = scaledWidths[i];
    page.drawImage(img, {
      x: xFromLeft,
      y: 0,
      width,
      height: pageHeight,
    });
    xFromLeft += width;
  });

  return page;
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

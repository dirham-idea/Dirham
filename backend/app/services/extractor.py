import base64
import io
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from docx import Document
from docx.table import Table
from pdfminer.high_level import extract_text as pdfminer_extract_text
from PIL import Image
import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
import requests
import time
from app.config import settings, Config
from app.exceptions import ExtractionFailed


SCANNED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.heic', '.bmp', '.tiff'}

NVIDIA_NIM_OCR_URL = "https://ai.api.nvidia.com/v1/cv/nvidia/nemoretriever-ocr"
NIM_OCR_ATTEMPTS = 3
NIM_OCR_RETRY_DELAY = 2.0  # seconds, times the attempt number

# Beyond this, nemoretriever-ocr's internal preprocessing downsamples the
# image so much that small text becomes illegible and it silently returns
# zero detections instead of an error. Applies to the longest side.
MAX_OCR_DIMENSION_PX = 3000

# Beyond this height:width ratio, the model's downsampling shrinks small text
# past legibility well before MAX_OCR_DIMENSION_PX kicks in. Split into
# tiles shaped like a normal document page instead.
TALL_ASPECT_THRESHOLD = 1.8
TILE_ASPECT = 1.4
TILE_OVERLAP_RATIO = 0.15

# A page with almost no text is OCR'd when one image covers at least this
# share of it.
SCANNED_PAGE_COVERAGE = 0.5


def _clamp_to_max_dimension(pil_image: Image.Image) -> Image.Image:
    longest_side = max(pil_image.width, pil_image.height)
    if longest_side <= MAX_OCR_DIMENSION_PX:
        return pil_image
    scale = MAX_OCR_DIMENSION_PX / longest_side
    new_size = (round(pil_image.width * scale), round(pil_image.height * scale))
    return pil_image.resize(new_size, Image.Resampling.LANCZOS)


class DocumentExtractor:
    """
    A worker class responsible for extracting text from documents.
    It supports DOCX, PDF (with digital text preference and OCR fallback),
    and scanned images (photographed/scanned documents, via OCR).

    OCR runs against NVIDIA's hosted nemoretriever-ocr NIM rather than a
    local engine, so no OCR binary or language pack needs to be installed.
    """
    def __init__(self, config: Config):
        self.config = config

    def extract(self, file_path: Path) -> str:
        """
        Main method to extract text based on file extension.

        Args:
            file_path: The Path object pointing to the document.

        Returns:
            The extracted text content.

        Raises:
            ExtractionFailed: the format is unsupported, or parsing/OCR
            failed. Never returns an "Error: ..." sentinel string — a
            caller storing the return value as contract content would
            otherwise silently save the failure as if it were real text
            (FR-EXT-05/D-3).
        """
        file_path = Path(file_path)
        suffix = file_path.suffix.lower()

        if suffix == '.pdf':
            return self._extract_pdf(file_path)
        elif suffix == '.docx':
            return self._extract_docx(file_path)
        elif suffix in SCANNED_IMAGE_EXTENSIONS:
            return self._ocr_image(file_path)
        else:
            raise ExtractionFailed(f"Unsupported file format {file_path.suffix}.")

    def _extract_docx(self, file_path: Path) -> str:
        print(f"Processing digital DOCX file: {file_path.name}")
        try:
            document = Document(file_path)
            blocks = []
            # Paragraphs and tables in document order (tables used to be
            # appended after all the text, away from their clause), with no
            # marker text of our own: clause text is cut from this verbatim.
            for block in document.iter_inner_content():
                if isinstance(block, Table):
                    blocks.extend(" | ".join(cell.text for cell in row.cells) for row in block.rows)
                else:
                    blocks.append(block.text)
            return "\n\n".join(blocks)
        except Exception as e:
            raise ExtractionFailed(f"Error extracting DOCX text: {e}") from e

    def _extract_pdf(self, file_path: Path) -> str:
        """The PDF's own text layer, page by page, OCRing only the pages that
        have none (a scan, or a scanned page inside a digital PDF).

        pdfium reads text about 20 times faster than pdfminer and keeps
        Arabic in logical order (pdfminer returned each Arabic line
        reversed). pdfminer stays as the fallback for a PDF pdfium can't
        open."""
        min_chars = self.config.ocr.min_text_length
        try:
            pdf = pdfium.PdfDocument(file_path)
        except Exception as e:
            print(f"pdfium could not open the PDF ({e}); trying pdfminer.")
            try:
                text = pdfminer_extract_text(file_path)
            except Exception as e2:
                raise ExtractionFailed(f"Error reading PDF: {e2}") from e2
            if len(text.strip()) < min_chars:
                raise ExtractionFailed("This PDF has no readable text and could not be opened for OCR.")
            return text

        try:
            pages = [_page_text(pdf[i]) for i in range(len(pdf))]
            total = sum(len(t.strip()) for t in pages)
            if total < min_chars:
                to_ocr = list(range(len(pages)))  # a scan
            else:
                # A page with (almost) no text but an image is a scanned page.
                to_ocr = [i for i, t in enumerate(pages) if len(t.strip()) < min_chars and _has_image(pdf[i])]
            if to_ocr:
                print(f"PDF: OCR for {len(to_ocr)} of {len(pages)} page(s), text layer for the rest.")
                for i, text in zip(to_ocr, self._ocr_pdf_pages(pdf, to_ocr)):
                    pages[i] = text
            else:
                print(f"PDF is digital ({total} chars, {len(pages)} pages), using its text layer.")
            return "\n\n".join(t.strip("\n") for t in pages if t.strip())
        except ExtractionFailed:
            raise
        except Exception as e:
            raise ExtractionFailed(f"Error during PDF extraction: {e}") from e
        finally:
            pdf.close()

    def _ocr_pdf_pages(self, pdf, page_indexes: list) -> list:
        """OCRs the given pages concurrently (OCR_CONCURRENCY requests at a
        time) and returns their texts in order. Pages are rendered one at a
        time here (pdfium is not thread-safe) and kept only as JPEG bytes."""
        base_scale = self.config.ocr.dpi / 72.0
        tiles = []  # (page position, jpeg bytes)
        for position, index in enumerate(page_indexes):
            page = pdf[index]
            # A tall/combined page (e.g. several photos stacked onto one
            # PDF page) at a fixed DPI can render far beyond the OCR
            # model's effective resolution, which silently returns zero
            # detections instead of an error. Cap the scale so the
            # longest rendered side stays within a size the model
            # actually reads text at.
            width_pt, height_pt = page.get_size()
            scale = min(base_scale, MAX_OCR_DIMENSION_PX / max(width_pt, height_pt))
            image = page.render(scale=scale).to_pil()
            tiles.extend((position, _jpeg(tile)) for tile in _tiles(image))
        texts = self._ocr_many([data for _, data in tiles])
        by_page = [[] for _ in page_indexes]
        for (position, _), text in zip(tiles, texts):
            if text:
                by_page[position].append(text)
        return ["\n".join(parts) for parts in by_page]

    def _ocr_image(self, file_path: Path) -> str:
        """OCRs a scanned/photographed document image via NVIDIA NIM."""

        try:
            print(f"Processing scanned image with NVIDIA NIM OCR: {file_path.name}")
            with Image.open(file_path) as pil_image:
                pil_image = _clamp_to_max_dimension(pil_image)
                pil_image = pil_image.convert("RGB")
                return self._nim_ocr(pil_image)
        except ExtractionFailed:
            raise
        except Exception as e:
            raise ExtractionFailed(f"Error during image OCR extraction: {e}") from e

    def _nim_ocr(self, pil_image: Image.Image) -> str:
        """OCRs one page image via NVIDIA NIM, tiling it first if it is
        unusually tall (see _tiles)."""
        return "\n".join(t for t in self._ocr_many([_jpeg(tile) for tile in _tiles(pil_image)]) if t)

    def _ocr_many(self, images: list) -> list:
        """OCR texts for JPEG images, in order, OCR_CONCURRENCY at a time:
        pages used to go one after another, so a 10-page scan waited for 10
        round-trips in a row. The first failure fails the whole document."""
        if not images:
            return []
        if len(images) == 1:
            return [self._nim_request(images[0])]
        with ThreadPoolExecutor(max_workers=max(1, settings.OCR_CONCURRENCY)) as pool:
            return list(pool.map(self._nim_request, images))

    def _nim_ocr_single(self, pil_image: Image.Image) -> str:
        """OCRs one image (or tile) with NIM and returns its text in reading order."""
        return self._nim_request(_jpeg(pil_image))

    def _nim_request(self, jpeg: bytes) -> str:
        if not settings.NVIDIA_NIM_API_KEY:
            raise ExtractionFailed("NVIDIA_NIM_API_KEY is not configured.")

        encoded_image = base64.b64encode(jpeg).decode("utf-8")
        payload = {
            "input": [{"type": "image_url", "url": f"data:image/jpeg;base64,{encoded_image}"}],
            "merge_levels": ["paragraph"],
        }
        # The hosted endpoint now and then lets one request hang or answers
        # 429/5xx; one such page used to fail the whole upload. Transient
        # errors are retried; a real refusal (bad key, bad image) is not.
        for attempt in range(1, NIM_OCR_ATTEMPTS + 1):
            try:
                response = requests.post(
                    NVIDIA_NIM_OCR_URL,
                    headers={
                        "Authorization": f"Bearer {settings.NVIDIA_NIM_API_KEY}",
                        "Accept": "application/json",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                    timeout=(10, 60),
                )
                response.raise_for_status()
                break
            except requests.RequestException as e:
                status = getattr(getattr(e, "response", None), "status_code", None)
                transient = status is None or status == 429 or status >= 500
                if not transient or attempt == NIM_OCR_ATTEMPTS:
                    raise ExtractionFailed(f"NVIDIA NIM OCR request failed: {e}") from e
                time.sleep(NIM_OCR_RETRY_DELAY * attempt)

        results = response.json().get("data", [])
        if not results:
            return ""

        detections = results[0].get("text_detections", [])

        def reading_order(detection: dict) -> tuple:
            points = detection["bounding_box"]["points"]
            return (min(p["y"] for p in points), min(p["x"] for p in points))

        detections.sort(key=reading_order)
        return "\n".join(d["text_prediction"]["text"] for d in detections)


def _page_text(page) -> str:
    textpage = page.get_textpage()
    try:
        return textpage.get_text_bounded()
    finally:
        textpage.close()


def _has_image(page) -> bool:
    """True when an image covers most of the page, as a scanned page's does.
    A logo, stamp or signature image doesn't count: OCRing those pages cost
    a round-trip for nothing (and needs the OCR service at all)."""
    width, height = page.get_size()
    if not width or not height:
        return False
    for obj in page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_IMAGE], max_depth=2):
        left, bottom, right, top = obj.get_pos()
        if (right - left) * (top - bottom) >= SCANNED_PAGE_COVERAGE * width * height:
            return True
    return False


def _tiles(pil_image: Image.Image) -> list:
    """The image itself, or, when it is unusually tall (e.g. several photos
    stacked onto one PDF page), page-shaped overlapping tiles of it. The
    model silently returns zero detections, not an error, once its internal
    downsampling shrinks the text below legibility, which happens well
    before MAX_OCR_DIMENSION_PX on a very tall image."""
    width, height = pil_image.size
    if width == 0 or height / width <= TALL_ASPECT_THRESHOLD:
        return [pil_image]
    tile_height = round(width * TILE_ASPECT)
    step = max(1, tile_height - round(tile_height * TILE_OVERLAP_RATIO))
    tiles, y = [], 0
    while True:
        bottom = min(y + tile_height, height)
        tiles.append(pil_image.crop((0, y, width, bottom)))
        if bottom >= height:
            return tiles
        y += step


def _jpeg(pil_image: Image.Image) -> bytes:
    """JPEG instead of PNG: a 300 dpi page is several MB as PNG and a few
    hundred KB as JPEG at this quality, which is what the upload to the
    OCR service spends its time on."""
    buffer = io.BytesIO()
    pil_image.convert("RGB").save(buffer, format="JPEG", quality=90)
    return buffer.getvalue()

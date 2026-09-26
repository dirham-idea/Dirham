import base64
import io
from pathlib import Path
from docx import Document
from pdfminer.high_level import extract_text as pdfminer_extract_text
from PIL import Image
import pypdfium2 as pdfium
import requests
from app.config import get_config, settings, Config


SCANNED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.heic', '.bmp', '.tiff'}

NVIDIA_NIM_OCR_URL = "https://ai.api.nvidia.com/v1/cv/nvidia/nemoretriever-ocr"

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
            The extracted text content or an error message.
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
            return f"Error: Unsupported file format {file_path.suffix}."

    def _extract_docx(self, file_path: Path) -> str:
        print(f"Processing digital DOCX file: {file_path.name}")
        try:
            document = Document(file_path)
            full_text = []

            for paragraph in document.paragraphs:
                full_text.append(paragraph.text)

            for table in document.tables:
                for row in table.rows:
                    row_text = " | ".join(cell.text for cell in row.cells)
                    full_text.append(f"\n---TABLE ROW---\n{row_text}")

            return "\n\n".join(full_text)
        except Exception as e:
            return f"Error extracting DOCX text: {e}"

    def _extract_pdf(self, file_path: Path) -> str:
        """Extracts text from a PDF, falling back to OCR if digital text is insufficient."""

        ocr_config = self.config.ocr

        # 1. Try Digital Extraction
        try:
            digital_text = pdfminer_extract_text(file_path)

            # Check if digital text length is sufficient (i.e., not a scanned document)
            if len(digital_text.strip()) >= ocr_config.min_text_length:
                print(f"PDF is digital (length {len(digital_text.strip())}), using fast extraction.")
                return digital_text

            print(f"Digital text length ({len(digital_text.strip())}) is too short. Falling back to OCR.")
        except Exception as e:
            # Catch exceptions from pdfminer (e.g., malformed PDF)
            print(f"Digital extraction failed ({e}). Falling back to OCR.")

        # 2. OCR Extraction
        return self._ocr_pdf(file_path)

    def _ocr_pdf(self, file_path: Path) -> str:
        """Renders each PDF page to an image and OCRs it via NVIDIA NIM."""

        ocr_config = self.config.ocr
        full_ocr_text = []

        try:
            # Load PDF document
            pdf_document = pdfium.PdfDocument(file_path)

            # Calculate scale factor for DPI (e.g., 300 dpi / 72 base dpi)
            base_scale = ocr_config.dpi / 72.0

            for page_index in range(len(pdf_document)):
                print(f"Processing Page {page_index + 1} with NVIDIA NIM OCR...")
                page = pdf_document.get_page(page_index)

                # A tall/combined page (e.g. several photos stacked onto one
                # PDF page) at a fixed DPI can render far beyond the OCR
                # model's effective resolution, which silently returns zero
                # detections instead of an error. Cap the scale so the
                # longest rendered side stays within a size the model
                # actually reads text at.
                page_width_pt, page_height_pt = page.get_size()
                longest_side_pt = max(page_width_pt, page_height_pt)
                scale = min(base_scale, MAX_OCR_DIMENSION_PX / longest_side_pt)

                # Render page to a PIL Image object
                bitmap = page.render(scale=scale)
                pil_image = bitmap.to_pil()

                page_text = self._nim_ocr(pil_image)
                full_ocr_text.append(page_text)

            return "\n\n---PAGE BREAK---\n\n".join(full_ocr_text)

        except Exception as e:
            return f"Error during PDF OCR extraction: {e}"

    def _ocr_image(self, file_path: Path) -> str:
        """OCRs a scanned/photographed document image via NVIDIA NIM."""

        try:
            print(f"Processing scanned image with NVIDIA NIM OCR: {file_path.name}")
            with Image.open(file_path) as pil_image:
                pil_image = _clamp_to_max_dimension(pil_image)
                pil_image = pil_image.convert("RGB")
                return self._nim_ocr(pil_image)
        except Exception as e:
            return f"Error during image OCR extraction: {e}"

    def _nim_ocr(self, pil_image: Image.Image) -> str:
        """
        OCRs one page image via NVIDIA NIM, tiling it first if it's unusually
        tall (e.g. several photos stacked onto one PDF page). The model
        silently returns zero detections — not an error — once an image's
        internal downsampling shrinks the text below legibility, which
        happens well before MAX_OCR_DIMENSION_PX on a very tall/sparse image.
        Splitting into normally-proportioned chunks keeps each chunk's text
        at a size the model actually reads.
        """
        width, height = pil_image.size
        if width == 0 or height / width <= TALL_ASPECT_THRESHOLD:
            return self._nim_ocr_single(pil_image)

        tile_height = round(width * TILE_ASPECT)
        overlap = round(tile_height * TILE_OVERLAP_RATIO)
        step = max(1, tile_height - overlap)

        texts = []
        y = 0
        while True:
            bottom = min(y + tile_height, height)
            tile_text = self._nim_ocr_single(pil_image.crop((0, y, width, bottom)))
            if tile_text:
                texts.append(tile_text)
            if bottom >= height:
                break
            y += step

        return "\n".join(texts)

    def _nim_ocr_single(self, pil_image: Image.Image) -> str:
        """Sends one page image (or tile of one) to the NVIDIA nemoretriever-ocr NIM and returns its text in reading order."""

        if not settings.NVIDIA_NIM_API_KEY:
            return "Error: NVIDIA_NIM_API_KEY is not configured."

        buffer = io.BytesIO()
        pil_image.save(buffer, format="PNG")
        encoded_image = base64.b64encode(buffer.getvalue()).decode("utf-8")

        try:
            response = requests.post(
                NVIDIA_NIM_OCR_URL,
                headers={
                    "Authorization": f"Bearer {settings.NVIDIA_NIM_API_KEY}",
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                },
                json={
                    "input": [
                        {"type": "image_url", "url": f"data:image/png;base64,{encoded_image}"}
                    ],
                    "merge_levels": ["paragraph"],
                },
                timeout=60,
            )
            response.raise_for_status()
        except requests.RequestException as e:
            return f"Error: NVIDIA NIM OCR request failed: {e}"

        results = response.json().get("data", [])
        if not results:
            return ""

        detections = results[0].get("text_detections", [])

        def reading_order(detection: dict) -> tuple:
            points = detection["bounding_box"]["points"]
            return (min(p["y"] for p in points), min(p["x"] for p in points))

        detections.sort(key=reading_order)
        return "\n".join(d["text_prediction"]["text"] for d in detections)


# --- Worker Function ---

def document_extraction_worker(file_path: str) -> str:
    """
    The main worker entry point.

    In a real system, this would be called by a task queue (like Celery)
    with a path to a file in a storage bucket.
    """
    file_path_obj = Path(file_path)
    print(f"Starting extraction worker for file: {file_path_obj.name}")

    try:
        # Get the global, validated configuration
        config = get_config()

        # Initialize the extractor with the config
        extractor = DocumentExtractor(config)
        extracted_text = extractor.extract(file_path_obj)

        return extracted_text

    except Exception as e:
        print(f"CRITICAL WORKER FAILURE: {e}")
        return f"Extraction failed: {e}"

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
            scale = ocr_config.dpi / 72.0

            for page_index in range(len(pdf_document)):
                print(f"Processing Page {page_index + 1} with NVIDIA NIM OCR...")
                page = pdf_document.get_page(page_index)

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
                pil_image = pil_image.convert("RGB")
                return self._nim_ocr(pil_image)
        except Exception as e:
            return f"Error during image OCR extraction: {e}"

    def _nim_ocr(self, pil_image: Image.Image) -> str:
        """Sends one page image to the NVIDIA nemoretriever-ocr NIM and returns its text in reading order."""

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

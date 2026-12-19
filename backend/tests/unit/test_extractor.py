"""DocumentExtractor must never turn a failure into an "Error: ..." string
that a caller could save as contract content (FR-EXT-05, D-3) — every
failure path should raise ExtractionFailed instead."""
from pathlib import Path

import pytest
import requests
from PIL import Image

from app.config import Config
from app.exceptions import ExtractionFailed
from app.services import extractor as extractor_module
from app.services.extractor import DocumentExtractor


@pytest.fixture
def extractor() -> DocumentExtractor:
    return DocumentExtractor(Config())


def test_unsupported_format_raises(extractor):
    with pytest.raises(ExtractionFailed):
        extractor.extract(Path("contract.xyz"))


def test_docx_parse_failure_raises(extractor, monkeypatch):
    def _boom(_path):
        raise ValueError("not a real docx")

    monkeypatch.setattr(extractor_module, "Document", _boom)

    with pytest.raises(ExtractionFailed):
        extractor._extract_docx(Path("contract.docx"))


def test_missing_nim_api_key_raises(extractor, monkeypatch):
    monkeypatch.setattr(extractor_module.settings, "NVIDIA_NIM_API_KEY", None)

    with pytest.raises(ExtractionFailed):
        extractor._nim_ocr_single(Image.new("RGB", (10, 10)))


def test_nim_request_failure_raises(extractor, monkeypatch):
    monkeypatch.setattr(extractor_module.settings, "NVIDIA_NIM_API_KEY", "test-key")

    def _boom(*args, **kwargs):
        raise requests.RequestException("connection reset")

    monkeypatch.setattr(extractor_module.requests, "post", _boom)
    monkeypatch.setattr(extractor_module, "NIM_OCR_RETRY_DELAY", 0)

    with pytest.raises(ExtractionFailed):
        extractor._nim_ocr_single(Image.new("RGB", (10, 10)))


class _Resp:
    def __init__(self, status, data=None):
        self.status_code, self._data = status, data or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}", response=self)

    def json(self):
        return self._data


def test_nim_timeout_is_retried_then_succeeds(extractor, monkeypatch):
    monkeypatch.setattr(extractor_module.settings, "NVIDIA_NIM_API_KEY", "test-key")
    monkeypatch.setattr(extractor_module, "NIM_OCR_RETRY_DELAY", 0)
    calls = []

    def _flaky(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise requests.ReadTimeout("read timed out")
        return _Resp(200, {"data": []})

    monkeypatch.setattr(extractor_module.requests, "post", _flaky)
    extractor._nim_ocr_single(Image.new("RGB", (10, 10)))
    assert len(calls) == 2


def test_nim_client_error_is_not_retried(extractor, monkeypatch):
    monkeypatch.setattr(extractor_module.settings, "NVIDIA_NIM_API_KEY", "test-key")
    monkeypatch.setattr(extractor_module, "NIM_OCR_RETRY_DELAY", 0)
    calls = []

    def _refused(*args, **kwargs):
        calls.append(1)
        return _Resp(401)

    monkeypatch.setattr(extractor_module.requests, "post", _refused)
    with pytest.raises(ExtractionFailed):
        extractor._nim_ocr_single(Image.new("RGB", (10, 10)))
    assert len(calls) == 1


def test_image_ocr_wraps_unexpected_failure(extractor, monkeypatch, tmp_path):
    image_path = tmp_path / "scan.png"
    Image.new("RGB", (10, 10)).save(image_path)

    def _boom(_self, _image):
        raise RuntimeError("decoder crashed")

    monkeypatch.setattr(DocumentExtractor, "_nim_ocr", _boom)

    with pytest.raises(ExtractionFailed):
        extractor.extract(image_path)


# --- Fast path: text layer, per-page OCR, concurrent OCR -------------------

import threading
import time

import pypdfium2 as pdfium
from docx import Document as DocxDocument

FIXTURE_PDF = Path(__file__).resolve().parent.parent / "fixtures" / "pdf" / "digital_fr_ar.pdf"
COLOURS = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0)]


def _scan_pdf(path, colours):
    """An image-only PDF, one solid colour per page (no text layer)."""
    pages = [Image.new("RGB", (620, 877), c) for c in colours]
    pages[0].save(path, save_all=True, append_images=pages[1:])
    return path


def _colour_name(jpeg: bytes) -> str:
    import io
    r, g, b = Image.open(io.BytesIO(jpeg)).convert("RGB").getpixel((5, 5))
    return {(1, 0, 0): "red", (0, 1, 0): "green", (0, 0, 1): "blue", (1, 1, 0): "yellow"}[
        (int(r > 128), int(g > 128), int(b > 128))
    ]


class _FakeNim:
    def __init__(self, delay=0.0):
        self.delay, self.calls, self.active, self.peak = delay, 0, 0, 0
        self._lock = threading.Lock()

    def __call__(self, _self, jpeg):
        with self._lock:
            self.calls += 1
            self.active += 1
            self.peak = max(self.peak, self.active)
        time.sleep(self.delay)
        with self._lock:
            self.active -= 1
        return f"page {_colour_name(jpeg)}"


def test_digital_pdf_uses_its_text_layer_without_ocr(extractor, monkeypatch):
    monkeypatch.setattr(DocumentExtractor, "_nim_request", lambda *_: pytest.fail("no OCR for a digital PDF"))
    text = extractor.extract(FIXTURE_PDF)
    assert "Article 2 - Durée" in text
    # Arabic in logical order (pdfminer returned it reversed: "ةدالما")
    assert "يلتزم" in text and "مزتلي" not in text


def test_scanned_pdf_pages_are_ocred_concurrently_and_kept_in_order(extractor, monkeypatch, tmp_path):
    fake = _FakeNim(delay=0.2)
    monkeypatch.setattr(DocumentExtractor, "_nim_request", lambda self, jpeg: fake(self, jpeg))
    monkeypatch.setattr(extractor_module.settings, "OCR_CONCURRENCY", 4)
    text = extractor.extract(_scan_pdf(tmp_path / "scan.pdf", COLOURS))
    assert text.split("\n\n") == ["page red", "page green", "page blue", "page yellow"]
    # several requests in flight at once: not one page after another
    # (no wall-clock check, CI runners are too slow for one)
    assert fake.calls == 4 and fake.peak > 1
    assert "PAGE BREAK" not in text


def test_only_the_scanned_page_of_a_mixed_pdf_is_ocred(extractor, monkeypatch, tmp_path):
    fake = _FakeNim()
    monkeypatch.setattr(DocumentExtractor, "_nim_request", lambda self, jpeg: fake(self, jpeg))
    mixed = pdfium.PdfDocument(FIXTURE_PDF)
    mixed.import_pages(pdfium.PdfDocument(_scan_pdf(tmp_path / "annex.pdf", [(0, 0, 255)])))
    mixed.save(tmp_path / "mixed.pdf")
    text = extractor.extract(tmp_path / "mixed.pdf")
    assert fake.calls == 1
    assert "Article 1 - Objet" in text and text.endswith("page blue")


def test_an_ocr_failure_fails_the_whole_scan(extractor, monkeypatch, tmp_path):
    def _boom(_self, _jpeg):
        raise ExtractionFailed("NVIDIA NIM OCR request failed: 429")

    monkeypatch.setattr(DocumentExtractor, "_nim_request", _boom)
    with pytest.raises(ExtractionFailed, match="429"):
        extractor.extract(_scan_pdf(tmp_path / "scan.pdf", COLOURS[:2]))


def test_ocr_sends_jpeg(extractor, monkeypatch):
    monkeypatch.setattr(extractor_module.settings, "NVIDIA_NIM_API_KEY", "test-key")
    sent = {}

    class _Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"data": []}

    def _post(url, headers, json, timeout):
        sent["url"] = json["input"][0]["url"]
        return _Response()

    monkeypatch.setattr(extractor_module.requests, "post", _post)
    extractor._nim_ocr_single(Image.new("RGB", (10, 10)))
    assert sent["url"].startswith("data:image/jpeg;base64,")


def test_docx_keeps_tables_in_place_and_adds_no_markers(extractor, tmp_path):
    doc = DocxDocument()
    doc.add_paragraph("Article 1 - Prix")
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text, table.rows[0].cells[1].text = "Lot 1", "100 DA"
    doc.add_paragraph("Article 2 - Durée")
    doc.save(tmp_path / "c.docx")
    assert extractor.extract(tmp_path / "c.docx") == "Article 1 - Prix\n\nLot 1 | 100 DA\n\nArticle 2 - Durée"


def test_a_text_light_page_with_only_a_small_image_is_not_ocred(extractor, monkeypatch, tmp_path):
    monkeypatch.setattr(DocumentExtractor, "_nim_request", lambda *_: pytest.fail("a logo page is not a scan"))
    # a page with a small stamp-sized image (about 4% of the page)
    stamp = pdfium.PdfDocument.new()
    stamp_page = stamp.new_page(595, 842)
    image = pdfium.PdfImage.new(stamp)
    image.set_bitmap(pdfium.PdfBitmap.from_pil(Image.new("RGB", (100, 100), (255, 0, 0))))
    image.set_matrix(pdfium.PdfMatrix().scale(120, 120).translate(400, 60))
    stamp_page.insert_obj(image)
    stamp_page.gen_content()
    mixed = pdfium.PdfDocument(FIXTURE_PDF)
    mixed.import_pages(stamp)
    mixed.save(tmp_path / "with-stamp.pdf")
    assert "Article 1 - Objet" in extractor.extract(tmp_path / "with-stamp.pdf")

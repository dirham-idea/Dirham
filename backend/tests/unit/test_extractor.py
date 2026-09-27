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

    with pytest.raises(ExtractionFailed):
        extractor._nim_ocr_single(Image.new("RGB", (10, 10)))


def test_image_ocr_wraps_unexpected_failure(extractor, monkeypatch, tmp_path):
    image_path = tmp_path / "scan.png"
    Image.new("RGB", (10, 10)).save(image_path)

    def _boom(_self, _image):
        raise RuntimeError("decoder crashed")

    monkeypatch.setattr(DocumentExtractor, "_nim_ocr", _boom)

    with pytest.raises(ExtractionFailed):
        extractor.extract(image_path)

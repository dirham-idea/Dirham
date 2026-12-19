"""Response header helpers."""

import re
import unicodedata
from urllib.parse import quote


def content_disposition(disposition: str, filename: str) -> str:
    """A Content-Disposition header that survives any file name.

    HTTP headers are Latin-1: a raw "Contrat — Batimed.pdf" or an Arabic
    name raised UnicodeEncodeError and turned the download into a 500. The
    plain `filename` gets an ASCII stand-in (accents dropped, the rest
    replaced) for old clients, and `filename*` carries the real name in
    UTF-8 (RFC 6266 / 5987), which every current browser uses.
    """
    name = (filename or "download").replace("\r", " ").replace("\n", " ").strip() or "download"
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    ascii_name = re.sub(r'[^A-Za-z0-9._ -]+', "_", ascii_name)
    ascii_name = re.sub(r"\s+", " ", ascii_name).strip(" _") or "download"
    return f"{disposition}; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name, safe='')}"


def export_filename(file_name: str | None, extension: str = ".pdf") -> str:
    """"contrat.pdf" → "contrat.pdf", not "contrat.pdf.pdf"."""
    base = re.sub(r"(\.(pdf|docx?|txt|png|jpe?g))+$", "", file_name or "", flags=re.I) or "contract"
    return base + extension

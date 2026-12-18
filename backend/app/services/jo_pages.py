"""The real Journal Officiel page behind a law citation (FR-LAW-18).

A citation carries the JO issue's PDF link with its page
(`https://www.joradp.dz/FTP/jo-francais/2018/F2018034.pdf#page=11`). This
fetches that PDF, only from `JO_PAGE_HOSTS` and without following redirects
(the URL comes from our own data, but it is still a URL the server fetches),
keeps it on disk, and renders the page as a PNG with pypdfium2, the quoted
words highlighted where they are found in the page's own text layer.
"""
import asyncio
import hashlib
import io
import os
import re
import unicodedata
from dataclasses import dataclass
from typing import List, Optional, Tuple
from urllib.parse import urlsplit

import httpx
import pypdfium2 as pdfium
from PIL import Image, ImageDraw

from app.config import settings
from app.exceptions import BadRequest, NotFound, SourceUnavailable
from app.logger import logger

RENDER_SCALE = 2.0  # 144 dpi: small print stays legible
HIGHLIGHT = (255, 170, 0, 90)
OUTLINE = (234, 88, 12, 255)
# A quote not found whole is matched in runs of at least MIN_RUN chars
# (spaces dropped), and shown only if they cover this share of it.
MIN_RUN = 12
MIN_MATCHED_SHARE = 0.6

_lock = asyncio.Lock()


@dataclass
class PageImage:
    png: bytes
    page: int
    pages: int
    quote_found: bool


def allowed_hosts() -> List[str]:
    return [h.strip().lower() for h in settings.JO_PAGE_HOSTS.split(",") if h.strip()]


def parse_source(url: str, page: Optional[int] = None) -> Tuple[str, int]:
    """(PDF URL without fragment, 1-based page) of an allowed JO link."""
    parts = urlsplit(url or "")
    if parts.scheme != "https" or (parts.hostname or "").lower() not in allowed_hosts():
        raise BadRequest("Only Journal Officiel links can be shown")
    if parts.username or parts.password or parts.port not in (None, 443):
        raise BadRequest("Only Journal Officiel links can be shown")
    if not parts.path.lower().endswith(".pdf"):
        raise BadRequest("Not a Journal Officiel PDF")
    if page is None:
        m = re.search(r"(?:^|&)page=(\d+)", parts.fragment or "")
        page = int(m.group(1)) if m else 1
    if page < 1:
        raise BadRequest("Page numbers start at 1")
    clean = f"https://{parts.hostname.lower()}{parts.path}" + (f"?{parts.query}" if parts.query else "")
    return clean, page


def _cache_path(url: str) -> str:
    return os.path.join(settings.JO_PAGE_CACHE_DIR, hashlib.sha256(url.encode()).hexdigest() + ".pdf")


async def fetch_pdf(url: str) -> bytes:
    """The PDF's bytes, from the disk cache or the JO. One download at a time:
    two viewers of a new issue would otherwise both download it."""
    path = _cache_path(url)
    if os.path.exists(path):
        with open(path, "rb") as f:
            return f.read()
    async with _lock:
        if os.path.exists(path):
            with open(path, "rb") as f:
                return f.read()
        try:
            async with httpx.AsyncClient(timeout=settings.JO_PAGE_TIMEOUT, follow_redirects=False) as client:
                async with client.stream("GET", url) as resp:
                    if resp.status_code == 404:
                        raise NotFound("This Journal Officiel issue is not on joradp.dz")
                    if resp.status_code != 200:
                        raise SourceUnavailable(f"joradp.dz answered {resp.status_code}")
                    chunks, size = [], 0
                    async for chunk in resp.aiter_bytes():
                        size += len(chunk)
                        if size > settings.JO_PAGE_MAX_BYTES:
                            raise SourceUnavailable("The Journal Officiel PDF is larger than allowed")
                        chunks.append(chunk)
        except httpx.HTTPError as e:
            logger.warning("[jo-pages] fetch failed for %s: %s", url, e)
            raise SourceUnavailable(f"joradp.dz could not be reached: {type(e).__name__}") from e
        data = b"".join(chunks)
        if not data.startswith(b"%PDF"):
            raise SourceUnavailable("joradp.dz did not return a PDF")
        os.makedirs(settings.JO_PAGE_CACHE_DIR, exist_ok=True)
        tmp = f"{path}.part"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
        return data


def _fold(ch: str) -> str:
    """One char, compared case-, accent- and apostrophe-insensitively."""
    if ch in "’‘ʼ`´":
        return "'"
    if ch in "«»“”":
        return '"'
    base = unicodedata.normalize("NFKD", ch.lower())
    return "".join(c for c in base if not unicodedata.combining(c))


def squash_with_index(text: str) -> Tuple[str, List[int]]:
    """`text` without spaces or hyphens, folded, and for each kept char the
    index of the char it came from."""
    out, index = [], []
    for i, ch in enumerate(text):
        if ch.isspace() or ch in "-­‐‑":
            continue
        for f in _fold(ch):
            out.append(f)
            index.append(i)
    return "".join(out), index


def find_spans(page_text: str, quote: str) -> List[Tuple[int, int]]:
    """Char spans (start, end exclusive) of `page_text` covering `quote`: the
    whole quote if it is there, else the runs of it found in order."""
    hay, index = squash_with_index(page_text)
    needle, _ = squash_with_index(re.sub(r"\.{3,}|…|\[\.\.\.\]", " ", quote or ""))
    if len(needle) < 12 or not hay:
        return []

    def span(at: int, length: int) -> Tuple[int, int]:
        return index[at], index[at + length - 1] + 1

    at = hay.find(needle)
    if at >= 0:
        return [span(at, len(needle))]
    # Not there whole: a running header, a footnote or the other column cut
    # into it. Walk the quote, taking the longest run found after the last
    # one each time, and keep the result only if most of the quote matched.
    spans, qpos, hpos, matched = [], 0, 0, 0
    while len(needle) - qpos >= MIN_RUN:
        if hay.find(needle[qpos:qpos + MIN_RUN], hpos) < 0:
            qpos += 1
            continue
        lo, hi = MIN_RUN, len(needle) - qpos
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if hay.find(needle[qpos:qpos + mid], hpos) >= 0:
                lo = mid
            else:
                hi = mid - 1
        at = hay.find(needle[qpos:qpos + lo], hpos)
        spans.append(span(at, lo))
        hpos, qpos, matched = at + lo, qpos + lo, matched + lo
    return spans if matched >= MIN_MATCHED_SHARE * len(needle) else []


def render_page(data: bytes, page: int, quote: Optional[str] = None) -> PageImage:
    pdf = pdfium.PdfDocument(data)
    try:
        pages = len(pdf)
        if page > pages:
            raise NotFound(f"This issue has {pages} pages, not {page}")
        pg = pdf[page - 1]
        img = pg.render(scale=RENDER_SCALE).to_pil().convert("RGBA")
        found = False
        if quote:
            tp = pg.get_textpage()
            # An explicit count keeps char indices aligned with the rects
            # (the default call is redirected to get_text_bounded()).
            text = tp.get_text_range(0, tp.count_chars())
            height = pg.get_height()
            overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
            draw = ImageDraw.Draw(overlay)
            for start, end in find_spans(text, quote):
                for i in range(tp.count_rects(start, end - start)):
                    left, bottom, right, top = tp.get_rect(i)
                    box = [left * RENDER_SCALE - 2, (height - top) * RENDER_SCALE - 2,
                           right * RENDER_SCALE + 2, (height - bottom) * RENDER_SCALE + 2]
                    draw.rectangle(box, fill=HIGHLIGHT)
                    found = True
            img = Image.alpha_composite(img, overlay)
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="PNG", optimize=True)
        return PageImage(buf.getvalue(), page, pages, found)
    finally:
        pdf.close()


async def page_image(url: str, page: Optional[int] = None, quote: Optional[str] = None) -> PageImage:
    pdf_url, page_no = parse_source(url, page)
    data = await fetch_pdf(pdf_url)
    return await asyncio.to_thread(render_page, data, page_no, quote)

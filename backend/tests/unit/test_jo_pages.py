"""The real JO page behind a citation (FR-LAW-18): which links may be
fetched, how a quote is located in the page's text, and the render. The JO
itself is never reached: PDFs are built here and httpx is stubbed."""
import httpx
import pytest

from app.config import settings
from app.exceptions import BadRequest, NotFound, SourceUnavailable
from app.services import jo_pages


def _pdf(lines):
    """A one-page PDF whose text layer holds `lines` (Helvetica, ASCII)."""
    text = "BT /F1 12 Tf 72 720 Td 14 TL " + " ".join(f"({l}) Tj T*" for l in lines) + " ET"
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(text)} >>\nstream\n{text}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return out


def test_a_jo_link_gives_its_pdf_and_page():
    url, page = jo_pages.parse_source("https://www.joradp.dz/FTP/jo-francais/2018/F2018034.pdf#page=18")
    assert (url, page) == ("https://www.joradp.dz/FTP/jo-francais/2018/F2018034.pdf", 18)
    assert jo_pages.parse_source("https://www.joradp.dz/a.pdf#page=3", page=5)[1] == 5
    assert jo_pages.parse_source("https://joradp.dz/a.pdf")[1] == 1


@pytest.mark.parametrize("url", [
    "https://evil.example/F2018034.pdf",
    "http://www.joradp.dz/FTP/F2018034.pdf",           # not https
    "https://www.joradp.dz.evil.example/F.pdf",
    "https://user@www.joradp.dz/F.pdf",
    "https://www.joradp.dz:8443/F.pdf",
    "https://www.joradp.dz/FTP/index.htm",              # not a PDF
    "file:///etc/passwd",
])
def test_only_jo_pdfs_may_be_fetched(url):
    with pytest.raises(BadRequest):
        jo_pages.parse_source(url)


def test_a_quote_is_found_across_line_breaks_case_accents_and_apostrophes():
    page = "Art. 44. — Le responsable d’un traitement ne peut\r\ntransférer, les données"
    [(start, end)] = jo_pages.find_spans(page, "le responsable d'un traitement ne peut transferer")
    assert page[start:end].startswith("Le responsable") and page[start:end].endswith("transférer")


def test_a_quote_not_found_whole_is_found_piece_by_piece():
    page = "aaaa Le responsable du traitement doit choisir un sous-traitant bbbb qui apporte des garanties suffisantes cccc"
    spans = jo_pages.find_spans(page, "Le responsable du traitement doit choisir un sous-traitant qui apporte des garanties suffisantes")
    assert len(spans) >= 2
    assert "bbbb" not in "".join(page[s:e] for s, e in spans)


def test_a_short_or_missing_quote_highlights_nothing():
    assert jo_pages.find_spans("Le responsable", "la loi") == []
    assert jo_pages.find_spans("Le responsable du traitement", "rien de tout cela ici") == []


def test_the_page_is_rendered_and_says_whether_the_quote_is_on_it():
    data = _pdf(["Art. 7 - Le traitement ne peut etre effectue", "qu avec le consentement expres."])
    hit = jo_pages.render_page(data, 1, "Le traitement ne peut etre effectue qu avec le consentement")
    assert hit.png.startswith(b"\x89PNG") and hit.pages == 1 and hit.quote_found
    miss = jo_pages.render_page(data, 1, "une phrase qui ne figure pas sur la page")
    assert not miss.quote_found
    with pytest.raises(NotFound):
        jo_pages.render_page(data, 2)


@pytest.fixture
def jo(monkeypatch, tmp_path):
    """Serves `jo.responses[url]` for GETs through httpx, counting calls."""
    monkeypatch.setattr(settings, "JO_PAGE_CACHE_DIR", str(tmp_path))
    state = {"responses": {}, "calls": 0}

    def handler(request):
        state["calls"] += 1
        status, body = state["responses"].get(str(request.url), (404, b""))
        return httpx.Response(status, content=body)

    real = httpx.AsyncClient
    monkeypatch.setattr(jo_pages.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    return state


async def test_a_pdf_is_fetched_once_then_served_from_disk(jo):
    url = "https://www.joradp.dz/FTP/jo-francais/2018/F2018034.pdf"
    jo["responses"][url] = (200, _pdf(["Art. 1 - Objet de la loi et champ d application"]))
    first = await jo_pages.page_image(url + "#page=1", None, "Objet de la loi et champ")
    second = await jo_pages.page_image(url + "#page=1")
    assert first.quote_found and second.png and jo["calls"] == 1


async def test_a_missing_issue_is_not_found_and_a_non_pdf_is_an_error(jo):
    with pytest.raises(NotFound):
        await jo_pages.page_image("https://www.joradp.dz/FTP/missing.pdf")
    jo["responses"]["https://www.joradp.dz/FTP/html.pdf"] = (200, b"<html>maintenance</html>")
    with pytest.raises(SourceUnavailable):
        await jo_pages.page_image("https://www.joradp.dz/FTP/html.pdf")
    jo["responses"]["https://www.joradp.dz/FTP/down.pdf"] = (503, b"")
    with pytest.raises(SourceUnavailable):
        await jo_pages.page_image("https://www.joradp.dz/FTP/down.pdf")

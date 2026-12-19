"""Web policy discovery (FR-POL-05/06/07): search → fetch → structure → verify.

An LLM alone would happily invent statutes, so every candidate must be
grounded in a page this module actually fetched: the agent only sees the
fetched text, and `verify_candidates` drops anything citing a URL outside
that set, or a clause whose verbatim excerpt is not on that page. Only the
official hosts configured for the policy's country are read
(POLICY_SOURCE_ALLOWLIST): a blog is dropped, never ranked lower.
"""
import io
from pathlib import Path
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx
import trafilatura
from agno.agent import Agent
from duckduckgo_search import DDGS
from pydantic import BaseModel, Field

from app.exceptions import WebSearchUnavailable
from app.logger import logger
from app.config import settings
from app.services.jurisdictions import EU_MEMBERS, to_code
from app.services.law_library import load_law_file
from app.services.llm import agent_model_kwargs, classify_llm_error, structured_content
from app.services.rule_engine import normalize

MAX_SOURCES = 5
RESULTS_PER_QUERY = 8
FETCH_TIMEOUT_SECONDS = 10
MAX_PAGE_BYTES = 2 * 1024 * 1024
# Keeps the whole prompt within what a local 14B model handles inside
# LLM_TIMEOUT. Filled with the page's most relevant articles (select_passages),
# not its first characters, which were often a table of contents.
MAX_SOURCE_CHARS = 5000
MIN_SOURCE_CHARS = 300
# Shorter "excerpts" ("la loi", "Article 3") would match any page (FR-POL-07).
MIN_EXCERPT_CHARS = 40
MAX_QUERIES = 6

USER_AGENT = "Mozilla/5.0 (compatible; DerhamPolicyDiscovery/1.0)"


@dataclass
class SearchHit:
    url: str
    title: str
    snippet: str = ""
    # The official text already in the law library, read instead of the
    # page: old Journal officiel issues are scans with no text layer.
    text: Optional[str] = None


@dataclass
class Source:
    url: str
    title: str
    text: str  # what the agent reads: the selected passages
    full_text: str = ""  # the whole page, which excerpts are checked against
    retrieved_at: str = ""


class DiscoveredClause(BaseModel):
    title: str = Field(description="Short name of the obligation")
    text: str = Field(description="The obligation, paraphrased as one or two plain sentences")
    source_excerpt: str = Field(
        default="", description="The words of the source that state this obligation, copied character for character (at least one full sentence)"
    )
    article_ref: Optional[str] = Field(default=None, description="The article it comes from, as the source numbers it (e.g. 'Article 39')")


class DiscoveredPolicy(BaseModel):
    name: str = Field(description="Name of the law or regulation, e.g. 'Federal Data Protection Act (BDSG)'")
    description: str = Field(description="One or two sentences on what it covers and who it applies to")
    source_url: str = Field(description="URL of the source this policy was drawn from, copied exactly from the list")
    clauses: List[DiscoveredClause] = Field(default_factory=list)


class DiscoveredPolicies(BaseModel):
    policies: List[DiscoveredPolicy] = Field(default_factory=list)


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def _normalize_url(url: str) -> str:
    return url.strip().rstrip("/").lower()


def allowed_patterns(country: str) -> List[str]:
    """The configured official hosts for a policy's country (a catalog name
    or an ISO code); an EU member state also gets the EU's."""
    code = to_code(country)
    if not code:
        return []
    table = settings.POLICY_SOURCE_ALLOWLIST or {}
    patterns = list(table.get(code, []))
    if code in EU_MEMBERS and code != "EU":
        patterns += [p for p in table.get("EU", []) if p not in patterns]
    return patterns


def host_allowed(url: str, patterns: List[str]) -> bool:
    """Exact host or a subdomain of it, on whole labels: "legifrance.gouv.fr"
    allows www.legifrance.gouv.fr but never legifrance.gouv.fr.evil.com or
    notlegifrance.gouv.fr. "*.gov.dz" allows any subdomain of gov.dz."""
    if not url.startswith("https://") and not url.startswith("http://"):
        return False
    host = _host(url).rstrip(".")
    if not host:
        return False
    for pattern in patterns:
        base = pattern.lower().strip().lstrip("*").lstrip(".")
        if not base:
            continue
        if pattern.startswith("*."):
            if host.endswith("." + base):
                return True
        elif host == base or host.endswith("." + base):
            return True
    return False


def rank_hits(hits: List[SearchHit], patterns: List[str], limit: int = MAX_SOURCES) -> List[SearchHit]:
    """Only allowlisted pages (FR-POL-06), each once, at most two per host so
    one site can't fill every slot, in the search engine's order."""
    seen_urls: set[str] = set()
    per_host: Dict[str, int] = {}
    kept: List[SearchHit] = []
    for hit in hits:
        if not host_allowed(hit.url, patterns):
            continue
        url, host = _normalize_url(hit.url), _host(hit.url)
        if url in seen_urls or per_host.get(host, 0) >= 2:
            continue
        seen_urls.add(url)
        per_host[host] = per_host.get(host, 0) + 1
        kept.append(hit)
    return kept[:limit]


# The word for "law" in each country's language, so searches reach texts
# that are not in English (Algeria: French and Arabic).
_LAW_WORDS: Dict[str, Tuple[str, ...]] = {
    "DZ": ("loi", "قانون"), "FR": ("loi",), "BE": ("loi", "wet"), "LU": ("loi",), "DE": ("Gesetz",),
    "AT": ("Gesetz",), "MA": ("loi", "قانون"), "TN": ("loi", "قانون"), "EU": ("regulation", "règlement"),
}


# The catalog's fields are English, but the official sources of a French or
# Arabic-speaking country are not: "Anti-Money Laundering loi site:joradp.dz"
# matched nothing, so nearly every search ended with "no official source".
# Each field is searched with its own terms in each language.
_FIELD_TERMS: Dict[str, Dict[str, str]] = {
    "Finance": {"fr": "finances", "ar": "المالية"},
    "Anti-Money Laundering": {"fr": "blanchiment d'argent", "ar": "تبييض الأموال"},
    "Anti-Bribery & Corruption": {"fr": "corruption", "ar": "الفساد"},
    "Employment & Labor": {"fr": "relations de travail", "ar": "علاقات العمل"},
    "Labor": {"fr": "relations de travail", "ar": "علاقات العمل"},
    "Health & Safety": {"fr": "hygiène et sécurité", "ar": "الوقاية الصحية والأمن"},
    "Data Protection": {"fr": "données à caractère personnel", "ar": "المعطيات ذات الطابع الشخصي"},
    "Privacy": {"fr": "données à caractère personnel", "ar": "المعطيات ذات الطابع الشخصي"},
    "Procurement": {"fr": "marchés publics", "ar": "الصفقات العمومية"},
    "Environmental": {"fr": "protection de l'environnement", "ar": "حماية البيئة"},
    "Tax": {"fr": "impôts", "ar": "الضرائب"},
    "Consumer Protection": {"fr": "protection du consommateur", "ar": "حماية المستهلك"},
    "Competition": {"fr": "concurrence", "ar": "المنافسة"},
    "Intellectual Property": {"fr": "propriété intellectuelle", "ar": "الملكية الفكرية"},
    "Commercial": {"fr": "code de commerce", "ar": "القانون التجاري"},
    "Real Estate": {"fr": "bail", "ar": "الإيجار"},
    "Construction": {"fr": "construction", "ar": "البناء"},
    "Insurance": {"fr": "assurances", "ar": "التأمينات"},
    "Banking": {"fr": "monnaie et crédit", "ar": "النقد والقرض"},
    "Acceptable Use": {"fr": "cybercriminalité", "ar": "الجرائم المتصلة بتكنولوجيات الإعلام"},
    "Information Security": {"fr": "cybercriminalité", "ar": "الجرائم المتصلة بتكنولوجيات الإعلام"},
}
# The language of each law word of _LAW_WORDS.
_WORD_LANG: Dict[str, str] = {"loi": "fr", "قانون": "ar"}


def field_term(field: str, word: str) -> str:
    """The field in the language of `word`, or as given when unknown."""
    return _FIELD_TERMS.get(field, {}).get(_WORD_LANG.get(word, ""), field)


def _queries(field: str, country: str, patterns: List[str]) -> List[str]:
    """`site:` queries on the allowlisted hosts, in the country's languages."""
    code = to_code(country) or ""
    words = _LAW_WORDS.get(code, ()) or ("law",)
    hosts = [p.lstrip("*").lstrip(".") for p in patterns]
    queries = [f"{field_term(field, word)} {word} site:{host}" for host in hosts for word in words]
    queries.append(f"{country} {field} law official")
    return queries[:MAX_QUERIES]


LAW_DIR = Path(__file__).resolve().parent.parent / "law_corpus"

# A policy field and the law domain (app/law_corpus/domains.yaml) whose
# library texts are its official sources.
_FIELD_DOMAINS: Dict[str, str] = {
    "Employment & Labor": "labor",
    "Labor": "labor",
    "Health & Safety": "labor",
    "Data Protection": "data",
    "Procurement": "procurement",
}


def library_hits(field: str, country: str) -> List[SearchHit]:
    """The Journal officiel issues of the laws already in the library for the
    field's domain. The web search is unreliable (it can answer a `site:`
    query with unrelated pages), and these are official by construction, so
    they are read first; the allowlist still applies to them."""
    code, domain = to_code(country), _FIELD_DOMAINS.get(field)
    if not code or not domain:
        return []
    hits: List[SearchHit] = []
    for path in sorted((LAW_DIR / code.lower()).glob("*.yaml")):
        law = load_law_file(path)
        if law.domain == domain and law.source_url_fr:
            title = f"{law.jo_ref}: {law.kind.replace('_', ' ')} n° {law.number}"
            text = "\n\n".join(
                f"Art. {a.number}{' ' + a.suffix if a.suffix else ''}. {a.text_fr}"
                for a in law.articles if a.text_fr and not a.repealed_by
            )
            hits.append(SearchHit(url=law.source_url_fr, title=title, snippet=law.title_fr or "", text=text or None))
    return hits


def _ddg_text(query: str) -> List[dict]:
    return DDGS().text(query, max_results=RESULTS_PER_QUERY) or []


def search_sources(field: str, country: str) -> List[SearchHit]:
    """Runs the queries and returns the allowlisted hits. Raises
    WebSearchUnavailable only when the search engine itself failed — zero
    official results from a working search is a truthful "no official source
    found", not an error. A country with no configured hosts gets none."""
    patterns = allowed_patterns(country)
    if not patterns:
        return []
    library = library_hits(field, country)
    hits: List[SearchHit] = []
    errors: List[str] = []
    for query in _queries(field, country, patterns):
        try:
            results = _ddg_text(query)
        except Exception as e:
            logger.warning(f"[PolicyDiscovery] search failed for {query!r}: {e}")
            errors.append(str(e))
            continue
        for r in results:
            url = r.get("href") or r.get("url") or ""
            hits.append(SearchHit(url=url, title=r.get("title") or url, snippet=r.get("body") or ""))
    if not hits and errors and not library:
        raise WebSearchUnavailable(f"Web search failed: {errors[-1]}")
    hits = library + hits
    kept = rank_hits(hits, patterns)
    if len(kept) < len(hits):
        logger.info(f"[PolicyDiscovery] dropped {len(hits) - len(kept)} non-allowlisted or repeated hit(s)")
    return kept


def pdf_text(data: bytes) -> str:
    """The text layer of a PDF (JORADP issues are digital PDFs), pdfium
    first (keeps Arabic in logical order), pdfminer as the fallback. No OCR:
    a scanned page simply yields no text."""
    try:
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(data)
        try:
            pages = []
            for i in range(len(pdf)):
                page = pdf[i]
                textpage = page.get_textpage()
                pages.append(textpage.get_text_bounded())
                textpage.close()
                page.close()
            return "\n\n".join(p.strip() for p in pages if p.strip())
        finally:
            pdf.close()
    except Exception as e:
        logger.info(f"[PolicyDiscovery] pdfium could not read a PDF ({type(e).__name__}); trying pdfminer")
    try:
        from pdfminer.high_level import extract_text

        return extract_text(io.BytesIO(data)) or ""
    except Exception as e:
        logger.info(f"[PolicyDiscovery] pdfminer could not read a PDF ({type(e).__name__})")
        return ""


# Where an article starts: "Article 12", "Art. 12", "Article premier",
# "المادة 12", "§ 12" at the start of a line.
_ARTICLE_START = re.compile(
    r"(?m)^\s*(?:Article\s+(?:\d+|premier|1er)\b|Art\.\s*\d+|المادة\s*[\d٠-٩]+|المادة\s+\S+|§\s*\d+)"
)
_WORD = re.compile(r"\w{4,}", re.UNICODE)


def split_passages(text: str) -> List[str]:
    """The page cut at its article headers; without any, into paragraphs of
    up to ~1,200 characters."""
    starts = [m.start() for m in _ARTICLE_START.finditer(text)]
    if len(starts) >= 2:
        bounds = ([0] if starts[0] > 0 else []) + starts + [len(text)]
        return [text[a:b].strip() for a, b in zip(bounds, bounds[1:]) if text[a:b].strip()]
    out, buf = [], ""
    for para in re.split(r"\n\s*\n", text):
        if buf and len(buf) + len(para) > 1200:
            out.append(buf.strip())
            buf = ""
        buf += para + "\n\n"
    if buf.strip():
        out.append(buf.strip())
    return out


def select_passages(text: str, field: str, budget: int = MAX_SOURCE_CHARS) -> str:
    """The passages that share most words with the field, kept in the page's
    order, within the prompt budget. A passage larger than the budget is cut
    at it."""
    passages = split_passages(text)
    terms = {w.lower() for w in _WORD.findall(normalize(field))}

    def score(p: str) -> int:
        words = [w.lower() for w in _WORD.findall(normalize(p))]
        return sum(1 for w in words if w in terms)

    ranked = sorted(range(len(passages)), key=lambda i: (-score(passages[i]), i))
    chosen, used = [], 0
    for i in ranked:
        size = len(passages[i])
        if used + size > budget:
            if not chosen:
                chosen.append(i)
                passages[i] = passages[i][:budget]
                used = budget
            continue
        chosen.append(i)
        used += size
    return "\n\n".join(passages[i] for i in sorted(chosen))


def _fetch_one(hit: SearchHit, field: str = "") -> Optional[Source]:
    if hit.text:
        return Source(
            url=hit.url, title=hit.title, text=select_passages(hit.text, field), full_text=hit.text,
            retrieved_at=datetime.now(timezone.utc).isoformat(),
        )
    try:
        with httpx.Client(
            follow_redirects=True, timeout=FETCH_TIMEOUT_SECONDS, headers={"User-Agent": USER_AGENT}
        ) as client, client.stream("GET", hit.url) as response:
            if response.status_code != 200:
                return None
            # A redirect may leave the allowlist: the page read must be official too.
            final_url = str(response.url)
            if final_url != hit.url and not host_allowed(final_url, [_host(hit.url)]):
                logger.info(f"[PolicyDiscovery] {hit.url} redirected off its host; skipped")
                return None
            content_type = response.headers.get("content-type", "")
            is_pdf = "application/pdf" in content_type
            if not is_pdf and "html" not in content_type and "text/plain" not in content_type:
                return None
            body = b""
            for chunk in response.iter_bytes():
                body += chunk
                if len(body) > MAX_PAGE_BYTES:
                    break
            encoding = response.encoding or "utf-8"
    except Exception as e:
        logger.info(f"[PolicyDiscovery] fetch failed for {hit.url}: {e}")
        return None

    if is_pdf:
        text = pdf_text(body)
    else:
        html = body.decode(encoding, errors="replace")
        text = trafilatura.extract(html, include_comments=False, include_tables=True) or ""
    if len(text) < MIN_SOURCE_CHARS:
        return None
    return Source(
        url=hit.url, title=hit.title, text=select_passages(text, field), full_text=text,
        retrieved_at=datetime.now(timezone.utc).isoformat(),
    )


def fetch_sources(hits: List[SearchHit], field: str = "") -> List[Source]:
    """Fetches pages in parallel; unreadable pages are skipped, not fatal."""
    if not hits:
        return []
    with ThreadPoolExecutor(max_workers=len(hits)) as pool:
        fetched = list(pool.map(lambda h: _fetch_one(h, field), hits))
    return [s for s in fetched if s is not None]


INSTRUCTIONS = [
    "You turn public legal sources into compliance policies a company can check contracts against.",
    "Use ONLY the sources provided. Never add laws, articles, numbers or obligations that are not in them.",
    "Each policy is one law, regulation or official guideline found in the sources.",
    "Copy source_url exactly from the source it came from.",
    "Give each policy 2-8 clauses; each clause is one concrete obligation, paraphrased in plain English.",
    "For each clause, source_excerpt is the source's own words that state it, copied character for character in the source's language (at least one full sentence), and article_ref the article it is in, as the source numbers it.",
    "A clause you cannot back with words copied from the source must be left out.",
    "Skip sources that are unrelated to the requested field and country.",
    "If no source contains usable obligations, return an empty policies list.",
]


def create_policy_discovery_agent() -> Agent:
    return Agent(
        name="PolicyDiscoveryAgent",
        **agent_model_kwargs("primary", settings.LLM_REASONING_DISCOVERY),
        instructions=INSTRUCTIONS,
        stream=False,
        output_schema=DiscoveredPolicies,
    )


def _build_prompt(field: str, country: str, sources: List[Source]) -> str:
    blocks = "\n\n".join(
        f"[Source {i}] {s.title}\nURL: {s.url}\n{s.text}" for i, s in enumerate(sources, 1)
    )
    return (
        f"Field: {field}\nCountry: {country}\n\n"
        f"Draft the {field} policies that apply in {country}, using only these sources:\n\n{blocks}"
    )


def draft_policies(field: str, country: str, sources: List[Source]) -> List[DiscoveredPolicy]:
    agent = create_policy_discovery_agent()
    started = time.monotonic()
    try:
        response = agent.run(_build_prompt(field, country, sources))
    except Exception as e:
        logger.error(f"[PolicyDiscoveryAgent] failed after {time.monotonic() - started:.1f}s: {e}")
        raise classify_llm_error(e) from e
    logger.info(f"[PolicyDiscoveryAgent] completed in {time.monotonic() - started:.1f}s")
    return structured_content(response, DiscoveredPolicies, "PolicyDiscoveryAgent").policies


def excerpt_on_page(excerpt: Optional[str], page: str) -> bool:
    """FR-POL-07: the excerpt, normalized (case, accents, Arabic marks,
    spacing, apostrophes), is long enough and occurs in the fetched page."""
    norm = " ".join(normalize(excerpt or "").split())
    if len(norm) < MIN_EXCERPT_CHARS:
        return False
    return norm in " ".join(normalize(page or "").split())


def verify_candidates(
    drafted: List[DiscoveredPolicy], sources: List[Source], field: str, country: str
) -> List[dict]:
    """Keeps only candidates that cite a fetched source, and in them only the
    clauses whose verbatim excerpt is on that source's page, shaped as a
    bulk-create body (plus source_title for display). Drops are logged with
    the URL and the reason, never the text."""
    by_url = {_normalize_url(s.url): s for s in sources}
    candidates: List[dict] = []
    for policy in drafted:
        source = by_url.get(_normalize_url(policy.source_url))
        if source is None:
            logger.info(f"[PolicyDiscovery] dropped a policy: its source {policy.source_url!r} was not fetched")
            continue
        page = source.full_text or source.text
        clauses, dropped = [], 0
        for c in policy.clauses:
            if not (c.title.strip() and c.text.strip()):
                continue
            if not excerpt_on_page(c.source_excerpt, page):
                dropped += 1
                continue
            clauses.append(c)
        if dropped:
            logger.info(f"[PolicyDiscovery] {source.url}: dropped {dropped} clause(s) whose excerpt is not on the page")
        if not clauses or not policy.name.strip():
            if clauses == [] and policy.clauses:
                logger.info(f"[PolicyDiscovery] {source.url}: dropped a policy left with no verified clause")
            continue
        candidates.append({
            "name": policy.name.strip(),
            "description": policy.description.strip(),
            "country": country,
            "policy_type": field,
            "source_url": source.url,
            "source_title": source.title,
            "clauses": [
                {
                    "title": c.title.strip(),
                    "text": c.text.strip(),
                    "source_excerpt": c.source_excerpt.strip(),
                    "article_ref": (c.article_ref or "").strip() or None,
                    "source_url": source.url,
                    "retrieved_at": source.retrieved_at or None,
                }
                for c in clauses
            ],
        })
    return candidates

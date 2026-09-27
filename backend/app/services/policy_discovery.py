"""Web policy discovery (FR-POL-05): search → fetch → structure → verify.

An LLM alone would happily invent statutes, so every candidate must be
grounded in a page this module actually fetched: the agent only sees the
fetched text, and `verify_candidates` drops anything citing a URL outside
that set. Plain scraping can't do it alone either — legal sources differ per
country, so there is no one page structure to parse.
"""
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import List, Optional
from urllib.parse import urlparse

import httpx
import trafilatura
from agno.agent import Agent
from duckduckgo_search import DDGS
from pydantic import BaseModel, Field

from app.exceptions import WebSearchUnavailable
from app.logger import logger
from app.services.llm import classify_llm_error, get_model

MAX_SOURCES = 5
RESULTS_PER_QUERY = 8
FETCH_TIMEOUT_SECONDS = 10
MAX_PAGE_BYTES = 2 * 1024 * 1024
# Keeps the whole prompt within what a local 14B model handles inside
# LLM_TIMEOUT; the start of a legal page carries its scope and key duties.
MAX_SOURCE_CHARS = 5000
MIN_SOURCE_CHARS = 300

# Government / legislation hosts rank first: they are the primary source a
# reviewer would check anyway.
# Written as whole dot-delimited labels and matched against ".host.", so
# ".gov." hits "justice.gov" but not "govtech-blog.com".
OFFICIAL_MARKERS = (
    ".gov.", ".gouv.", ".gob.", ".go.", ".gv.", ".govt.", ".legislation.", ".legifrance.",
    ".europa.eu.", ".gesetze-im-internet.de.", ".ilo.org.", ".almeezan.qa.",
)
# Social, video and shopping hosts never hold usable legal text.
BLOCKED_MARKERS = (
    "youtube.", "facebook.", "linkedin.", "twitter.", "x.com", "instagram.", "tiktok.",
    "reddit.", "pinterest.", "amazon.", "quora.",
)

USER_AGENT = "Mozilla/5.0 (compatible; DerhamPolicyDiscovery/1.0)"


@dataclass
class SearchHit:
    url: str
    title: str
    snippet: str = ""


@dataclass
class Source:
    url: str
    title: str
    text: str


class DiscoveredClause(BaseModel):
    title: str = Field(description="Short name of the obligation")
    text: str = Field(description="The obligation, paraphrased as one or two plain sentences")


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


def _is_official(url: str) -> bool:
    host = f".{_host(url)}."
    return any(marker in host for marker in OFFICIAL_MARKERS)


def rank_hits(hits: List[SearchHit], limit: int = MAX_SOURCES) -> List[SearchHit]:
    """Drop junk hosts, keep one page per host, official hosts first (stable
    otherwise, so the search engine's relevance order still counts)."""
    seen_hosts: set[str] = set()
    unique: List[SearchHit] = []
    for hit in hits:
        host = _host(hit.url)
        if not host or not hit.url.startswith(("http://", "https://")):
            continue
        if any(marker in host for marker in BLOCKED_MARKERS) or host in seen_hosts:
            continue
        seen_hosts.add(host)
        unique.append(hit)
    unique.sort(key=lambda h: not _is_official(h.url))
    return unique[:limit]


def _queries(field: str, country: str) -> List[str]:
    return [
        f"{country} {field} law",
        f"{country} {field} regulation official",
        f"{country} {field} compliance requirements for companies",
    ]


def _ddg_text(query: str) -> List[dict]:
    return DDGS().text(query, max_results=RESULTS_PER_QUERY) or []


def search_sources(field: str, country: str) -> List[SearchHit]:
    """Runs the queries and returns ranked hits. Raises WebSearchUnavailable
    only when the search engine itself failed — zero results from a working
    search is a truthful empty answer, not an error."""
    hits: List[SearchHit] = []
    errors: List[str] = []
    for query in _queries(field, country):
        try:
            results = _ddg_text(query)
        except Exception as e:
            logger.warning(f"[PolicyDiscovery] search failed for {query!r}: {e}")
            errors.append(str(e))
            continue
        for r in results:
            url = r.get("href") or r.get("url") or ""
            hits.append(SearchHit(url=url, title=r.get("title") or url, snippet=r.get("body") or ""))
    if not hits and errors:
        raise WebSearchUnavailable(f"Web search failed: {errors[-1]}")
    return rank_hits(hits)


def _fetch_one(hit: SearchHit) -> Optional[Source]:
    try:
        with httpx.Client(
            follow_redirects=True, timeout=FETCH_TIMEOUT_SECONDS, headers={"User-Agent": USER_AGENT}
        ) as client, client.stream("GET", hit.url) as response:
            if response.status_code != 200:
                return None
            content_type = response.headers.get("content-type", "")
            if "html" not in content_type and "text/plain" not in content_type:
                return None
            body = b""
            for chunk in response.iter_bytes():
                body += chunk
                if len(body) > MAX_PAGE_BYTES:
                    break
            html = body.decode(response.encoding or "utf-8", errors="replace")
    except Exception as e:
        logger.info(f"[PolicyDiscovery] fetch failed for {hit.url}: {e}")
        return None

    text = trafilatura.extract(html, include_comments=False, include_tables=True) or ""
    if len(text) < MIN_SOURCE_CHARS:
        return None
    return Source(url=hit.url, title=hit.title, text=text[:MAX_SOURCE_CHARS])


def fetch_sources(hits: List[SearchHit]) -> List[Source]:
    """Fetches pages in parallel; unreadable pages are skipped, not fatal."""
    if not hits:
        return []
    with ThreadPoolExecutor(max_workers=len(hits)) as pool:
        fetched = list(pool.map(_fetch_one, hits))
    return [s for s in fetched if s is not None]


INSTRUCTIONS = [
    "You turn public legal sources into compliance policies a company can check contracts against.",
    "Use ONLY the sources provided. Never add laws, articles, numbers or obligations that are not in them.",
    "Each policy is one law, regulation or official guideline found in the sources.",
    "Copy source_url exactly from the source it came from.",
    "Give each policy 2-8 clauses; each clause is one concrete obligation, paraphrased in plain English.",
    "Skip sources that are unrelated to the requested field and country.",
    "If no source contains usable obligations, return an empty policies list.",
]


def create_policy_discovery_agent() -> Agent:
    return Agent(
        name="PolicyDiscoveryAgent",
        model=get_model("primary"),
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
    content = response.content
    if not isinstance(content, DiscoveredPolicies):
        raise classify_llm_error(ValueError("Policy discovery agent returned unstructured output"))
    return content.policies


def verify_candidates(
    drafted: List[DiscoveredPolicy], sources: List[Source], field: str, country: str
) -> List[dict]:
    """Keeps only candidates that cite a fetched source and carry clauses,
    shaped as a bulk-create body (plus source_title for display)."""
    by_url = {_normalize_url(s.url): s for s in sources}
    candidates: List[dict] = []
    for policy in drafted:
        source = by_url.get(_normalize_url(policy.source_url))
        clauses = [c for c in policy.clauses if c.title.strip() and c.text.strip()]
        if source is None or not clauses or not policy.name.strip():
            continue
        candidates.append({
            "name": policy.name.strip(),
            "description": policy.description.strip(),
            "country": country,
            "policy_type": field,
            "source_url": source.url,
            "source_title": source.title,
            "clauses": [{"title": c.title.strip(), "text": c.text.strip()} for c in clauses],
        })
    return candidates

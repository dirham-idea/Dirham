"""Ask the law (FR-LAW-11, #28): the AI Chat's law tools and the check that
every citation in its answer came from them.

Three tools, all read-only and global (law is not tenant data, but the chat
still only runs for a logged-in caller):

- `search_law`: the reviewed law library (`LAW_COLLECTION`, one point per
  article and language, text copied from the JO, FR-LAW-04), in force only
  unless asked otherwise.
- `get_law_article`: one library article by id, both languages.
- `search_journal`: the wider Journal Officiel corpus (`JO_COLLECTION`,
  #41), text by text. Wider but unreviewed, so the model is told to prefer
  the library and to say when it relies on the journal.

The model cites with markers, `[[DZ-LOI-18-07-art-7]]` or
`[[DZ-LOI-18-07-art-7: « quote »]]` (a journal text is `[[JO-118827]]`).
`CitationSession` remembers what the tools returned this turn, and
`verify_answer` keeps a marker only when its id was returned and its quote
is in that text after `rule_engine.normalize` (the FR-LAW-06 check,
`law_citations.quote_matches`). Anything else is reported as unverified and
shown as removed, never silently dropped.
"""
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from qdrant_client.models import FieldCondition, Filter, MatchAny, MatchValue

from app.config import settings
from app.logger import logger
from app.services import jo_corpus, retrieval
from app.services.embedding import TextDocumentProcessor
from app.services.law_citations import quote_matches
from app.services.law_domains import registry
from app.services.mcp_identity import McpIdentity

# Articles shown to the model per search, and the text kept per article in
# the tool result. The full text stays in the session for the quote check.
SEARCH_LIMIT = 6
PROMPT_TEXT_CHARS = 1500
JOURNAL_LIMIT = 5

NOT_COVERED = "The law library does not cover this question."

CITATION_RE = re.compile(
    r"\[\[\s*(?P<id>(?:DZ|JO)-[A-Za-z0-9\-]+?)\s*(?::\s*(?P<quote>[^\]]*?))?\s*\]\]"
)


# --- tools --------------------------------------------------------------------------

def _law_filter(domains: Optional[List[str]], include_repealed: bool) -> Filter:
    must: list = [FieldCondition(key="jurisdiction", match=MatchValue(value=settings.LAW_JURISDICTION))]
    if not include_repealed:
        must.append(FieldCondition(key="in_force", match=MatchValue(value=True)))
    if domains:
        must.append(FieldCondition(key="domains", match=MatchAny(any=domains)))
    return Filter(must=must)


async def _has_points(collection: str) -> bool:
    client = TextDocumentProcessor._require_client()
    names = {c.name for c in (await client.get_collections()).collections}
    if collection not in names:
        return False
    return (await client.count(collection_name=collection, exact=False)).count > 0


def merge_article_points(payloads: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """One entry per article: its French and Arabic points folded together,
    in the order the articles first appear (best score first)."""
    out: Dict[str, Dict[str, Any]] = {}
    for p in payloads:
        aid = p.get("article_id")
        if not aid:
            continue
        a = out.setdefault(aid, {
            "article_id": aid,
            "article": p.get("label") or str(p.get("number")),
            "law_id": p.get("law_id"),
            "law_title": p.get("law_title"),
            "jo_ref": p.get("jo_ref"),
            "in_force": p.get("in_force"),
            "wording_of": p.get("wording_of"),
            "amended_since": p.get("amended_by") or [],
            "nature": p.get("nature"),
            "review_status": p.get("review_status"),
            "reading_note": p.get("reading_note"),
            "text_fr": None,
            "text_ar": None,
            "source_url_fr": None,
            "source_url_ar": None,
        })
        lang = p.get("lang")
        if lang in ("fr", "ar") and not a[f"text_{lang}"]:
            a[f"text_{lang}"] = p.get("text")
            a[f"source_url_{lang}"] = p.get("source_url")
            if lang == "fr" and p.get("law_title"):
                a["law_title"] = p["law_title"]
    return list(out.values())


def _for_prompt(article: Dict[str, Any]) -> Dict[str, Any]:
    short = dict(article)
    for lang in ("fr", "ar"):
        text = short.get(f"text_{lang}")
        if text and len(text) > PROMPT_TEXT_CHARS:
            short[f"text_{lang}"] = text[:PROMPT_TEXT_CHARS] + " […]"
    return short


async def search_law(
    identity: McpIdentity,
    query: str,
    domain: Optional[str] = None,
    category: Optional[str] = None,
    include_repealed: bool = False,
) -> Dict[str, Any]:
    """Articles of the law library for a question. An empty library answers
    "not covered", an unreachable Qdrant or embedder raises (NFR-01)."""
    query = (query or "").strip()
    if not query:
        return {"articles": [], "note": "Empty query."}
    if not settings.LAW_RETRIEVAL_ENABLED:
        return {"articles": [], "note": "Law retrieval is disabled on this server."}
    domains: Optional[List[str]] = None
    if domain:
        if registry().get(domain) is None:
            return {"articles": [], "note": f"Unknown law domain {domain!r}; known: {', '.join(registry().slugs)}."}
        domains = [domain]
    elif category:
        domains = registry().domains_for_category(category)
    if not await _has_points(settings.LAW_COLLECTION):
        return {"articles": [], "note": NOT_COVERED + " No law is imported on this server."}
    found = await retrieval.retrieve(
        TextDocumentProcessor._require_client(),
        settings.LAW_COLLECTION,
        query,
        text_of=lambda p: p.payload.get("text") or "",
        query_filter=_law_filter(domains, include_repealed),
        top_k=SEARCH_LIMIT * 2,  # two languages per article
    )
    articles = merge_article_points([h.point.payload for h in found.hits])[:SEARCH_LIMIT]
    result: Dict[str, Any] = {"articles": articles, "reranked": found.reranked}
    if not articles:
        result["note"] = NOT_COVERED
    return result


async def get_law_article(identity: McpIdentity, article_id: str) -> Dict[str, Any]:
    """One library article, both languages, in or out of force."""
    client = TextDocumentProcessor._require_client()
    if not await _has_points(settings.LAW_COLLECTION):
        return {"article": None, "note": NOT_COVERED + " No law is imported on this server."}
    points, _ = await client.scroll(
        collection_name=settings.LAW_COLLECTION,
        scroll_filter=Filter(must=[FieldCondition(key="article_id", match=MatchValue(value=article_id))]),
        limit=4,
        with_payload=True,
        with_vectors=False,
    )
    merged = merge_article_points([p.payload for p in points])
    if not merged:
        return {"article": None, "note": f"No article {article_id!r} in the law library."}
    return {"article": merged[0]}


async def search_journal(
    identity: McpIdentity,
    query: str,
    year_from: Optional[int] = None,
    year_to: Optional[int] = None,
) -> Dict[str, Any]:
    """Texts of the Journal Officiel corpus (laws, ordinances, decrees,
    orders), repealed ones excluded. Not reviewed article by article."""
    query = (query or "").strip()
    if not query:
        return {"texts": [], "note": "Empty query."}
    if not await _has_points(settings.JO_COLLECTION):
        return {"texts": [], "note": "The Journal Officiel corpus is not loaded on this server."}
    hits = await jo_corpus.search_jo(
        TextDocumentProcessor._require_client(), query, limit=JOURNAL_LIMIT,
        year_from=year_from, year_to=year_to, exclude_repealed=True,
    )
    texts = [
        {
            "text_id": f"JO-{h.text_id}" if h.text_id else None,
            "title": h.title,
            "heading": h.heading,
            "text_type": h.text_type,
            "year": h.year,
            "edition": h.edition,
            "source_url": h.source_url,
            "excerpt": h.snippet,
            "amended_by": [f"JO-{t}" for t in h.amended_by],
        }
        for h in hits
    ]
    return {"texts": [t for t in texts if t["text_id"]], **({} if texts else {"note": "No matching text."})}


def for_model(tool: str, result: Dict[str, Any]) -> Dict[str, Any]:
    """The tool result as the model sees it: long articles cut, while the
    session keeps the whole text for the quote check."""
    if tool == "search_law":
        return {**result, "articles": [_for_prompt(a) for a in result.get("articles") or []]}
    if tool == "get_law_article" and result.get("article"):
        return {**result, "article": _for_prompt(result["article"])}
    return result


LAW_TOOLS = {"search_law": search_law, "get_law_article": get_law_article, "search_journal": search_journal}


# --- citation check -----------------------------------------------------------------

@dataclass
class CitationSession:
    """What the law tools returned this turn, by citable id."""

    articles: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    journal: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def record(self, tool: str, result: Dict[str, Any]) -> None:
        if tool == "search_law":
            for a in result.get("articles") or []:
                self.articles[a["article_id"]] = a
        elif tool == "get_law_article" and result.get("article"):
            a = result["article"]
            self.articles[a["article_id"]] = a
        elif tool == "search_journal":
            for t in result.get("texts") or []:
                self.journal[t["text_id"]] = t


@dataclass
class Citation:
    marker: str
    id: str
    quote: Optional[str]
    verified: bool
    reason: Optional[str] = None
    source: Optional[Dict[str, Any]] = None

    def as_dict(self) -> Dict[str, Any]:
        return {"marker": self.marker, "id": self.id, "quote": self.quote, "verified": self.verified,
                "reason": self.reason, "source": self.source}


def _clean_quote(raw: Optional[str]) -> Optional[str]:
    if raw is None:
        return None
    q = raw.strip().strip("«»\"“”'").strip()
    return q or None


def verify_answer(answer: str, session: CitationSession) -> List[Citation]:
    """Every citation marker in `answer`, verified or not, in order (one entry
    per distinct marker)."""
    out: List[Citation] = []
    seen = set()
    for m in CITATION_RE.finditer(answer or ""):
        marker = m.group(0)
        if marker in seen:
            continue
        seen.add(marker)
        cid, quote = m.group("id"), _clean_quote(m.group("quote"))
        if cid.startswith("JO-"):
            src = session.journal.get(cid)
            texts = [src.get("excerpt")] if src else []
        else:
            src = session.articles.get(cid)
            texts = [src.get("text_fr"), src.get("text_ar")] if src else []
        if src is None:
            out.append(Citation(marker, cid, quote, False, "not returned by a law tool this turn"))
        elif quote and not quote_matches(quote, *texts):
            out.append(Citation(marker, cid, quote, False, "quote not found in the official text"))
        else:
            out.append(Citation(marker, cid, quote, True, None, src))
    dropped = [c.id for c in out if not c.verified]
    if dropped:
        logger.info("[chat] %d of %d citations unverified: %s", len(dropped), len(out), dropped)
    return out

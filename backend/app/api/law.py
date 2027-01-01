"""The law library by domain (FR-FIELD-01, #48): the registered domains, and
the articles of one domain (its laws' articles plus articles that list it in
`also_domains`). Global, read-only reference data, like the law library
itself: any logged-in user can read it."""
from typing import Optional

from fastapi import APIRouter, Query, Response

from app.config import settings
from app.exceptions import HTTPBaseException
from app.logger import logger
from app.services import jo_pages
from app.services.law_domains import registry
from app.services.law_graph import LawGraph
from app.services.llm import classify_llm_error

router = APIRouter(prefix="/law", tags=["law"])


class UnknownLawDomain(HTTPBaseException):
    code = 400
    message = "Unknown law domain"


_Q_ARTICLES = """
MATCH (l:Law)-[:HAS_ARTICLE]->(a:Article)
WHERE $domain IN coalesce(a.domains, []) AND ($law_id IS NULL OR l.law_id = $law_id)
WITH l, a ORDER BY l.law_id, a.number
WITH collect({law: l, article: a}) AS rows
RETURN size(rows) AS total,
       [r IN rows[$offset..($offset + $limit)] | {
         article_id: r.article.article_id, law_id: r.law.law_id, number: r.article.number,
         domains: r.article.domains, in_force: r.article.in_force, review_status: r.article.review_status,
         text_fr: r.article.text_fr, text_ar: r.article.text_ar,
         reading_note: r.article.reading_note,
         source_url_fr: r.article.source_url_fr, source_url_ar: r.article.source_url_ar,
         law_title_fr: r.law.title_fr, law_title_ar: r.law.title_ar, jo_ref: r.law.jo_ref
       }] AS articles
"""


@router.get("/page-image")
async def page_image(
    url: str = Query(..., max_length=500),
    page: Optional[int] = Query(None, ge=1, le=2000),
    q: Optional[str] = Query(None, max_length=1500),
):
    """The real Journal Officiel page behind a citation, as a PNG with the
    quote highlighted (FR-LAW-18). Headers say which page of how many, and
    whether the quote was found on it."""
    img = await jo_pages.page_image(url, page, q)
    return Response(
        content=img.png,
        media_type="image/png",
        headers={
            "Cache-Control": "private, max-age=86400",
            "X-Page": str(img.page),
            "X-Pages": str(img.pages),
            "X-Quote-Found": "1" if img.quote_found else "0",
            "Access-Control-Expose-Headers": "X-Page, X-Pages, X-Quote-Found",
        },
    )


@router.get("/domains")
async def list_domains():
    return {
        "domains": [
            d.model_dump(include={"slug", "name", "name_fr", "name_ar", "is_base", "facts_schema", "default_for_categories"})
            for d in registry().domains
        ]
    }


@router.get("/articles")
async def list_articles(
    domain: str,
    law_id: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    if registry().get(domain) is None:
        raise UnknownLawDomain(
            f"Unknown law domain {domain!r}", extra_details={"domains": registry().slugs}
        )
    # A down graph is an error, never an empty domain (NFR-01).
    driver = await LawGraph.driver()
    try:
        res = await driver.execute_query(
            _Q_ARTICLES,
            {"domain": domain, "law_id": law_id, "offset": offset, "limit": limit},
            database_=settings.NEO4J_DATABASE,
        )
    except Exception as e:
        logger.error("[law] articles query failed: %s", e)
        raise classify_llm_error(e)
    row = res.records[0] if res.records else {"total": 0, "articles": []}
    return {"domain": domain, "total": row["total"], "offset": offset, "limit": limit, "articles": row["articles"]}

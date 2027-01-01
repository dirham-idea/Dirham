"""Law for a compliance check (FR-LAW-05, #25).

1. Per clause, hybrid search + rerank over `law_articles_bge_m3`
   (services/retrieval.py), filtered to the jurisdiction and `in_force`.
2. Expand the hits in the law graph (Neo4j):
   - follow AMENDED_BY to the current version of an article,
   - drop an article (or a whole law) that is REPEALED_BY something,
   - add the articles it REFERS_TO (depth 1),
   - cap the total so the prompt stays bounded.
3. Format it as its own prompt block, labelled as law and kept apart from
   the company policies, with an `article_id` per entry for the agents to cite.

Failure semantics (NFR-01): an unreachable embedder or Qdrant raises, as for
policies. "No law imported for this jurisdiction" and "law graph down" do
not fail the check: the check runs on policies alone and `skipped` says why,
so the result shows the law check did not happen instead of implying it
found nothing. Without the graph there is no repeal/amendment check, so
retrieved articles are never used ungraphed.
"""
import asyncio
import json
from datetime import datetime, timezone
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import FieldCondition, Filter, MatchAny, MatchValue

from app.config import settings
from app.exceptions import LLMUnavailable
from app.logger import logger
from app.services import retrieval
from app.services.rule_engine import LawLimit

# One round trip for every seed article: current version, repeal status (of
# the article or its law) and outgoing references.
_Q_EXPAND = """
UNWIND $ids AS id
MATCH (seed:Article {article_id: id})
OPTIONAL MATCH (seed)-[:AMENDED_BY*1..10]->(newer:Article)
WHERE NOT (newer)-[:AMENDED_BY]->(:Article)
WITH seed, coalesce(newer, seed) AS cur
OPTIONAL MATCH (law:Law)-[:HAS_ARTICLE]->(cur)
WITH seed, cur, law,
     exists { (cur)-[:REPEALED_BY]->() } AS article_repealed,
     (law IS NOT NULL AND exists { (law)-[:REPEALED_BY]->() }) AS law_repealed
OPTIONAL MATCH (cur)-[:REFERS_TO]->(ref:Article)
OPTIONAL MATCH (rlaw:Law)-[:HAS_ARTICLE]->(ref)
WITH seed, cur, law, article_repealed, law_repealed, ref,
     (ref IS NOT NULL AND (exists { (ref)-[:REPEALED_BY]->() }
       OR (rlaw IS NOT NULL AND exists { (rlaw)-[:REPEALED_BY]->() }))) AS ref_repealed
RETURN seed.article_id AS seed, cur { .* } AS current,
       law { .law_id, .title_fr, .title_ar, .jo_ref, .consolidated } AS law,
       article_repealed, law_repealed,
       collect(CASE WHEN ref IS NULL THEN null ELSE ref { .*, repealed: ref_repealed } END) AS refs
"""

# Numeric limits of the jurisdiction's law in force: not repealed (article
# or law) and not superseded by a newer version of the article.
_Q_LIMITS = """
MATCH (l:Law {jurisdiction: $jurisdiction})-[:HAS_ARTICLE]->(a:Article)
WHERE a.numeric_limits_json IS NOT NULL
  AND ($domains IS NULL OR any(d IN coalesce(a.domains, []) WHERE d IN $domains))
  AND (NOT $overriding_only OR coalesce(a.overriding, false))
  AND NOT exists { (a)-[:REPEALED_BY]->() } AND NOT exists { (l)-[:REPEALED_BY]->() }
  AND NOT exists { (a)-[:AMENDED_BY]->(:Article) }
RETURN a.article_id AS article_id, a.number AS number, a.numeric_limits_json AS limits,
       l.kind AS law_kind, l.number AS law_number, l.law_id AS law_id
"""


# Articles in force that state mandatory contract elements (FR-LAW-15), in
# the contract's law domains.
_Q_CHECKLIST = """
MATCH (l:Law {jurisdiction: $jurisdiction})-[:HAS_ARTICLE]->(a:Article)
WHERE a.mandatory_elements_json IS NOT NULL
  AND any(d IN coalesce(a.domains, []) WHERE d IN $domains)
  AND (NOT $overriding_only OR coalesce(a.overriding, false))
  AND NOT exists { (a)-[:REPEALED_BY]->() } AND NOT exists { (l)-[:REPEALED_BY]->() }
  AND NOT exists { (a)-[:AMENDED_BY]->(:Article) }
RETURN a { .* } AS article, l { .law_id, .title_fr, .title_ar, .jo_ref, .consolidated } AS law
"""


def limits_from_rows(rows: Iterable[Dict[str, Any]]) -> List[LawLimit]:
    out = []
    for r in rows:
        for lim in json.loads(r["limits"] or "[]"):
            # "Loi 18-07", not the law's long object title: it is read inside a finding's sentence.
            kind, number = r.get("law_kind"), r.get("law_number")
            label = f"{kind.replace('_', ' ').capitalize()} {number}" if kind and number else r.get("law_id")
            out.append(LawLimit(article_id=r["article_id"], number=r.get("number"), law_title=label, **lim))
    return out


# Laws that amend a given law and are not folded into its text yet.
_Q_AMENDING = """
UNWIND $law_ids AS lid
MATCH (l:Law {law_id: lid})-[:AMENDED_BY]->(o:Law)
WHERE NOT o.law_id IN coalesce(l.amendments_applied, [])
RETURN lid AS law_id, collect(o.law_id) AS amended_by
"""


@dataclass
class LawArticleContext:
    article_id: str
    law_id: str
    number: Optional[int]
    text_fr: Optional[str]
    text_ar: Optional[str]
    law_title: Optional[str]
    jo_ref: Optional[str]
    source_url: Optional[str]
    review_status: Optional[str]
    score: float
    role: str  # "retrieved" or "referenced"
    replaced: Optional[str] = None  # the older article_id this current version replaced
    amended_by: List[str] = field(default_factory=list)  # amending laws not folded in
    clause_ids: List[str] = field(default_factory=list)  # clauses it was retrieved for
    nature: Optional[str] = None  # imperative | suppletive | None = unknown (FR-LAW-14)
    label: Optional[str] = None  # "41 bis"; the number as the JO prints it
    wording_of: Optional[str] = None  # the amending law this text's wording comes from
    overriding: bool = False  # applies whatever the governing law (FR-LAW-16)
    reading_note: Optional[str] = None  # which version prevails when FR and AR disagree

    @property
    def display_number(self) -> str:
        return self.label or str(self.number)


@dataclass
class ChecklistElement:
    """A mandatory contract element stated by an article in force (FR-LAW-15)."""
    key: str
    element: str
    applies_when: str
    quote: str
    article_id: str
    categories: List[str] = field(default_factory=list)
    element_ar: Optional[str] = None
    quote_ar: Optional[str] = None


@dataclass
class LawContext:
    jurisdiction: str
    articles: List[LawArticleContext] = field(default_factory=list)
    dropped_repealed: List[str] = field(default_factory=list)
    limits: List[LawLimit] = field(default_factory=list)  # for the rule engine (FR-LAW-07)
    checklist: List[ChecklistElement] = field(default_factory=list)  # FR-LAW-15
    skipped: Optional[str] = None  # why the law check did not run
    # FR-LAW-09/16: covered | partial | not_covered | assumed (governing law
    # not known: checked against the default jurisdiction, never "covered").
    coverage: str = "assumed"
    not_covered_law: Optional[str] = None
    coverage_reason: Optional[str] = None
    # True when it should have run and could not (graph down/query failed):
    # a failed check (NFR-01). False for "disabled" or "no law imported".
    failed: bool = False

    @property
    def article_ids(self) -> List[str]:
        return [a.article_id for a in self.articles]


@dataclass
class Coverage:
    kind: str  # covered | partial | not_covered | assumed
    not_covered_law: Optional[str] = None
    reason: Optional[str] = None


def decide_coverage(jurisdictions: Optional[Dict[str, Any]], covered: str) -> Coverage:
    """FR-LAW-09/16 from the contract's jurisdictions (FR-COMP-09).

    - governing law = the covered jurisdiction → covered;
    - governing law foreign, a party or the place of performance in the
      covered jurisdiction → partial (overriding articles only);
    - governing law foreign, no connection → not_covered;
    - governing law not known (none read, absent, unclear, failed or stale)
      → assumed: checked against the covered jurisdiction as before, and
      said so, never reported as covered."""
    record = jurisdictions or {}
    values = record.get("values") or {}
    gov = values.get("governing_law") or {}
    if record.get("status") != "done" or gov.get("status") != "found" or not gov.get("value"):
        why = "the contract's governing law is not known"
        if record.get("status") == "failed":
            why = "the contract's jurisdictions could not be read"
        elif gov.get("status") == "unclear":
            why = "the contract's governing law is unclear"
        return Coverage("assumed", reason=f"{why}; checked against {covered} law by default")
    if record.get("stale"):
        return Coverage("assumed", reason=f"the contract changed since its jurisdictions were read; checked against {covered} law by default")
    law = str(gov["value"]).upper()
    if law == covered:
        return Coverage("covered")
    connected = (values.get("place_of_performance") or {}).get("status") == "found" and \
        str((values.get("place_of_performance") or {}).get("value") or "").upper() == covered
    parties = values.get("parties") or {}
    if parties.get("status") == "found":
        connected = connected or any(str((p or {}).get("country") or "").upper() == covered for p in parties.get("value") or [])
    if connected:
        return Coverage("partial", not_covered_law=law,
                        reason=f"checked against {covered} overriding rules only; {law} law (governing law) is not covered")
    return Coverage("not_covered", not_covered_law=law,
                    reason=f"{law} law governs the contract and is not covered by the law library")


def _law_filter(jurisdiction: str, domains: Optional[List[str]] = None, overriding_only: bool = False) -> Filter:
    """Articles in force of the jurisdiction; with `domains`, only those of
    the contract's law domains (FR-LAW-02/05): a data-hosting contract is not
    read against public procurement or labour law."""
    must = [
        FieldCondition(key="jurisdiction", match=MatchValue(value=jurisdiction)),
        FieldCondition(key="in_force", match=MatchValue(value=True)),
    ]
    if domains:
        must.append(FieldCondition(key="domains", match=MatchAny(any=list(domains))))
    if overriding_only:
        must.append(FieldCondition(key="overriding", match=MatchValue(value=True)))
    return Filter(must=must)


def _context_from_props(props: Dict[str, Any], law: Optional[Dict[str, Any]], score: float, role: str) -> LawArticleContext:
    law = law or {}
    return LawArticleContext(
        article_id=props["article_id"],
        law_id=props.get("law_id") or law.get("law_id"),
        number=props.get("number"),
        text_fr=props.get("text_fr"),
        text_ar=props.get("text_ar"),
        law_title=law.get("title_fr") or law.get("title_ar"),
        jo_ref=law.get("jo_ref"),
        source_url=props.get("source_url_fr") or props.get("source_url_ar"),
        review_status=props.get("review_status"),
        score=score,
        role=role,
        nature=props.get("nature"),
        label=props.get("label"),
        wording_of=props.get("wording_of"),
        overriding=bool(props.get("overriding")),
        reading_note=props.get("reading_note"),
    )


def checklist_from_rows(
    rows: Iterable[Dict[str, Any]], category: Optional[str]
) -> tuple[List[ChecklistElement], List[LawArticleContext]]:
    """(elements, their articles) for a contract of `category`. An element
    restricted to other categories is left out; a malformed one is skipped
    and logged, never guessed at."""
    elements: List[ChecklistElement] = []
    articles: List[LawArticleContext] = []
    for row in rows:
        props = row.get("article") or {}
        try:
            raw = json.loads(props.get("mandatory_elements_json") or "[]")
        except ValueError:
            logger.warning("[law] bad mandatory_elements_json on %s", props.get("article_id"))
            continue
        kept = [
            ChecklistElement(
                key=el["key"], element=el["element"], applies_when=el["applies_when"], quote=el["quote"],
                article_id=props["article_id"], categories=list(el.get("categories") or []),
                element_ar=el.get("element_ar"), quote_ar=el.get("quote_ar"),
            )
            for el in raw
            if el.get("key") and el.get("quote") and (not el.get("categories") or category in el["categories"])
        ]
        if kept:
            elements += kept
            articles.append(_context_from_props(props, row.get("law"), 0.0, "checklist"))
    return elements, articles


def apply_expansion(
    seeds: Dict[str, float],
    rows: Iterable[Dict[str, Any]],
    max_articles: int,
    seed_clauses: Optional[Dict[str, List[str]]] = None,
) -> tuple[List[LawArticleContext], List[str]]:
    """(articles, dropped_repealed) from the graph's answer for each seed.

    Pure: the rules FR-LAW-05 asks for, testable on stubbed graph rows.
    Retrieved articles come first (best score first), then their
    references; duplicates keep their first, strongest role.
    """
    seed_clauses = seed_clauses or {}
    retrieved: Dict[str, LawArticleContext] = {}
    referenced: Dict[str, LawArticleContext] = {}
    dropped: List[str] = []
    for row in sorted(rows, key=lambda r: seeds.get(r["seed"], 0.0), reverse=True):
        seed, current = row["seed"], row.get("current")
        if not current:
            continue
        if row.get("article_repealed") or row.get("law_repealed"):
            dropped.append(seed)
            continue
        score = seeds.get(seed, 0.0)
        cid = current["article_id"]
        if cid in retrieved:
            retrieved[cid].clause_ids = sorted(set(retrieved[cid].clause_ids) | set(seed_clauses.get(seed, [])))
        else:
            ctx = _context_from_props(current, row.get("law"), score, "retrieved")
            ctx.replaced = seed if cid != seed else None
            ctx.clause_ids = sorted(set(seed_clauses.get(seed, [])))
            retrieved[cid] = ctx
        for ref in row.get("refs") or []:
            rid = ref.get("article_id")
            if rid and rid not in retrieved and rid not in referenced and not ref.get("repealed"):
                # REFERS_TO can cross laws: only label it with the seed's law when it is that law.
                law = row.get("law") if ref.get("law_id") == (row.get("law") or {}).get("law_id") else None
                referenced[rid] = _context_from_props(ref, law, score, "referenced")
            if rid in referenced:
                # A citation of it is valid for the clauses its citing article was retrieved for.
                referenced[rid].clause_ids = sorted(set(referenced[rid].clause_ids) | set(seed_clauses.get(seed, [])))
    ordered = list(retrieved.values()) + [r for k, r in referenced.items() if k not in retrieved]
    return ordered[:max_articles], dropped


def _text_of(point: Any) -> str:
    return point.payload.get("text") or ""


async def _collection_has_law(qdrant: AsyncQdrantClient, jurisdiction: str, overriding_only: bool = False) -> bool:
    try:
        collections = await qdrant.get_collections()
        if settings.LAW_COLLECTION not in [c.name for c in collections.collections]:
            return False
        count = await qdrant.count(
            settings.LAW_COLLECTION, count_filter=_law_filter(jurisdiction, overriding_only=overriding_only), exact=False
        )
        return count.count > 0
    except Exception as e:
        from app.services.llm import classify_llm_error
        raise classify_llm_error(e)


async def resolve_law_context(
    clauses: List[Any],
    qdrant: AsyncQdrantClient,
    graph_driver_factory,
    jurisdiction: Optional[str] = None,
    domains: Optional[List[str]] = None,
    category: Optional[str] = None,
    coverage: Optional[Coverage] = None,
) -> LawContext:
    """Law articles for these clauses (objects with .clause_id and .text),
    plus the mandatory-elements checklist of the contract's law `domains`
    (FR-LAW-15) when they are given.

    `graph_driver_factory` is an async callable returning the Neo4j driver
    (`LawGraph.driver`); it raises LLMUnavailable when the graph is down.
    """
    jurisdiction = jurisdiction or settings.LAW_JURISDICTION
    coverage = coverage or Coverage("assumed")
    ctx = LawContext(jurisdiction=jurisdiction, coverage=coverage.kind,
                     not_covered_law=coverage.not_covered_law, coverage_reason=coverage.reason)
    overriding_only = coverage.kind == "partial"
    if coverage.kind == "not_covered":
        # FR-LAW-09: said, never a compliant result.
        ctx.skipped = f"not covered by the law library: {coverage.reason}"
        return ctx
    if not settings.LAW_RETRIEVAL_ENABLED:
        ctx.skipped = "law retrieval is disabled (LAW_RETRIEVAL_ENABLED=false)"
        return ctx
    if not await _collection_has_law(qdrant, jurisdiction):
        ctx.skipped = f"no {jurisdiction} law is imported yet (make law-import)"
        return ctx
    if overriding_only and not await _collection_has_law(qdrant, jurisdiction, overriding_only=True):
        # Partial coverage with nothing marked overriding yet: said, never
        # a law check that "found nothing" (NFR-01).
        ctx.skipped = f"{coverage.reason}, and no {jurisdiction} article is marked overriding yet"
        return ctx
    try:
        driver = await graph_driver_factory()
    except LLMUnavailable as e:
        ctx.skipped = f"the law graph is unavailable, so repeals and amendments can't be checked ({e.message})"
        ctx.failed = True
        return ctx

    # Per clause, concurrently but capped: law relevance is clause-specific.
    limit = asyncio.Semaphore(4)
    flt = _law_filter(jurisdiction, domains, overriding_only)

    async def search(clause):
        async with limit:
            return clause, await retrieval.retrieve(
                qdrant, settings.LAW_COLLECTION, clause.text, _text_of,
                query_filter=flt, top_k=settings.LAW_TOP_K_PER_CLAUSE,
            )

    seeds: Dict[str, float] = {}
    seed_clauses: Dict[str, List[str]] = {}
    for clause, found in await asyncio.gather(*(search(c) for c in clauses if (c.text or "").strip())):
        for hit in found.hits:
            aid = hit.point.payload.get("article_id")
            if not aid:
                continue
            seeds[aid] = max(seeds.get(aid, 0.0), hit.score)
            seed_clauses.setdefault(aid, []).append(str(clause.clause_id))
    try:
        res = await driver.execute_query(
            _Q_LIMITS, {"jurisdiction": jurisdiction, "domains": list(domains) if domains else None,
                        "overriding_only": overriding_only},
            database_=settings.NEO4J_DATABASE,
        )
        ctx.limits = limits_from_rows(r.data() for r in res.records)
        checklist_articles: List[LawArticleContext] = []
        if domains:
            res = await driver.execute_query(
                _Q_CHECKLIST, {"jurisdiction": jurisdiction, "domains": list(domains), "overriding_only": overriding_only},
                database_=settings.NEO4J_DATABASE
            )
            ctx.checklist, checklist_articles = checklist_from_rows((r.data() for r in res.records), category)
        articles, dropped = [], []
        if seeds:
            result = await driver.execute_query(_Q_EXPAND, {"ids": list(seeds)}, database_=settings.NEO4J_DATABASE)
            rows = [r.data() for r in result.records]
            articles, dropped = apply_expansion(seeds, rows, settings.LAW_CONTEXT_MAX_ARTICLES, seed_clauses)
        # The checklist's articles join the context (cited by its findings, shown
        # on the Law tab); one already retrieved keeps its retrieved role.
        have = {a.article_id for a in articles}
        articles += [a for a in checklist_articles if a.article_id not in have]
        if overriding_only:
            # FR-LAW-16: the graph expansion (current versions, REFERS_TO)
            # may bring in ordinary articles; only overriding ones apply.
            articles = [a for a in articles if a.overriding]
        law_ids = sorted({a.law_id for a in articles if a.law_id})
        amending: Dict[str, List[str]] = {}
        if law_ids:
            res = await driver.execute_query(_Q_AMENDING, {"law_ids": law_ids}, database_=settings.NEO4J_DATABASE)
            amending = {r["law_id"]: list(r["amended_by"]) for r in res.records}
    except Exception as e:
        ctx.skipped = f"the law graph query failed, so repeals and amendments can't be checked ({type(e).__name__})"
        ctx.failed = True
        logger.warning("[law] graph expansion failed: %s", type(e).__name__)
        return ctx
    for a in articles:
        a.amended_by = amending.get(a.law_id, [])
    ctx.articles, ctx.dropped_repealed = articles, dropped
    logger.info(
        "[law] %d articles for %d clauses (%d retrieved, %d repealed dropped, %d checklist elements)",
        len(articles), len(clauses), len(seeds), len(dropped), len(ctx.checklist),
    )
    return ctx


def format_law_context(ctx: LawContext) -> Optional[str]:
    """The prompt block: law only, one entry per article with the id the
    agents must cite. None when there is nothing to show."""
    if not ctx.articles:
        return None
    lines = []
    for a in ctx.articles:
        meta = [a.law_title or a.law_id, f"article {a.display_number}", a.jo_ref or ""]
        if a.wording_of:
            meta.append(f"text in force, as amended by {a.wording_of}")
        if a.amended_by:
            meta.append(f"original text; later amended by {', '.join(a.amended_by)}")
        if a.review_status and a.review_status != "reviewed":
            meta.append(f"text {a.review_status}, not yet reviewed")
        if a.role == "referenced":
            meta.append("cited by a retrieved article")
        meta.append(f"nature {a.nature}" if a.nature else "nature unknown")
        body = []
        if a.text_fr:
            body.append(f"FR: {a.text_fr}")
        if a.text_ar:
            body.append(f"AR: {a.text_ar}")
        if a.reading_note:
            body.append(f"HOW TO READ IT: {a.reading_note}")
        lines.append(f"[Law article_id={a.article_id} | {' | '.join(m for m in meta if m)}]\n" + "\n".join(body))
    return "\n\n".join(lines)


# Findings of one contract's last check, replaced wholesale on each run and
# scoped by org_id: the graph is shared by every org, the law is not private,
# findings are. CITES links only to articles that were in the prompt.
_Q_FINDINGS = """
OPTIONAL MATCH (old:Finding {org_id: $org_id, contract_id: $contract_id})
DETACH DELETE old
WITH count(*) AS _
UNWIND $findings AS f
CREATE (n:Finding {org_id: $org_id, contract_id: $contract_id, finding_id: f.finding_id,
                   title: f.title, severity: f.severity, domain: f.domain, checked_at: $checked_at})
WITH n, f
UNWIND (CASE WHEN size(f.cites) = 0 THEN [null] ELSE f.cites END) AS c
OPTIONAL MATCH (a:Article {article_id: c.article_id})
FOREACH (_ IN CASE WHEN a IS NULL THEN [] ELSE [1] END |
  CREATE (n)-[:CITES {quote: c.quote}]->(a))
"""


def finding_rows(findings: Iterable[Any], allowed_article_ids: Iterable[str]) -> tuple[List[Dict[str, Any]], int]:
    """(rows for _Q_FINDINGS, number of citations dropped because the
    article was not in the law given to the agents). Pure, for tests."""
    allowed = set(allowed_article_ids)
    rows, dropped = [], 0
    for f in findings:
        get = f.get if isinstance(f, dict) else lambda k, d=None, f=f: getattr(f, k, d)
        cites = []
        for ref in get("law_references") or []:
            aid = ref.get("article_id") if isinstance(ref, dict) else getattr(ref, "article_id", None)
            quote = ref.get("quote") if isinstance(ref, dict) else getattr(ref, "quote", None)
            if aid in allowed:
                cites.append({"article_id": aid, "quote": quote})
            else:
                dropped += 1
        rows.append({
            "finding_id": get("finding_id"),
            "title": get("title"),
            "severity": str(getattr(get("severity"), "value", get("severity"))),
            "domain": str(getattr(get("domain"), "value", get("domain"))),
            "cites": cites,
        })
    return rows, dropped


async def record_findings(org_id: Optional[str], contract_id: str, findings: List[Any], law: LawContext, graph_driver_factory) -> bool:
    """Write the check's findings into the law graph. Best effort: the
    findings of record are in Mongo, this is a derived index, so a graph
    outage is logged (and returns False) instead of failing a finished check."""
    if not org_id:
        return False
    rows, dropped = finding_rows(findings, law.article_ids)
    if dropped:
        logger.warning("[law] %d law citations named articles that were not provided; not linked", dropped)
    try:
        driver = await graph_driver_factory()
        await driver.execute_query(
            _Q_FINDINGS,
            {"org_id": org_id, "contract_id": contract_id, "findings": rows,
             "checked_at": datetime.now(timezone.utc).isoformat()},
            database_=settings.NEO4J_DATABASE,
        )
        return True
    except Exception as e:
        logger.warning("[law] could not record findings in the graph: %s", type(e).__name__)
        return False


# Article details and the edges between the slice's articles (FR-LAW-08).
_Q_SLICE = """
MATCH (a:Article) WHERE a.article_id IN $ids
OPTIONAL MATCH (l:Law)-[:HAS_ARTICLE]->(a)
RETURN a { .article_id, .law_id, .number, .text_fr, .text_ar, .source_url_fr, .source_url_ar,
           .review_status, .in_force, .needs_review_ar, .nature, .label, .wording_of, .reading_note } AS article,
       l { .law_id, .kind, .number, .title_fr, .title_ar, .jo_ref, .signature_date, .consolidated } AS law,
       exists { (a)-[:REPEALED_BY]->() } OR (l IS NOT NULL AND exists { (l)-[:REPEALED_BY]->() }) AS repealed,
       [(a)-[r:REFERS_TO|AMENDED_BY]->(b:Article) WHERE b.article_id IN $ids | {type: type(r), to: b.article_id}] AS out,
       [(l)-[:AMENDED_BY]->(o:Law) WHERE NOT o.law_id IN coalesce(l.amendments_applied, []) | o.law_id] AS law_amended_by
"""


def law_label(law: Optional[Dict[str, Any]], fallback: Optional[str]) -> Optional[str]:
    if law and law.get("kind") and law.get("number"):
        return f"{law['kind'].replace('_', ' ').capitalize()} {law['number']}"
    return (law or {}).get("law_id") or fallback


async def contract_law_slice(law_check: Optional[Dict[str, Any]], risks: Optional[List[Dict[str, Any]]], graph_driver_factory) -> Dict[str, Any]:
    """What a contract's last check used of the law, for the UI: articles
    (with the clauses they were retrieved for), the edges between them and
    the findings citing them. Findings come from the contract (Mongo, the
    findings of record); the article text and edges from the graph."""
    findings = [
        {"finding_id": r.get("finding_id"), "title": r.get("title"), "severity": r.get("severity"),
         "source": r.get("source"), "uncited": bool(r.get("uncited")),
         "clause_ids": [str(c.get("clause_id")) for c in r.get("affected_clauses") or []],
         "cites": [ref.get("article_id") for ref in r.get("law_references") or [] if ref.get("article_id")]}
        for r in risks or []
    ]
    if not law_check:
        return {"checked": False, "law_check": None, "articles": [], "edges": [], "findings": []}
    used = {u["article_id"]: u for u in law_check.get("used") or []}
    ids = sorted(set(used) | {a for f in findings for a in f["cites"]})
    articles, edges = [], []
    if ids:
        driver = await graph_driver_factory()  # LLMUnavailable when the graph is down: shown as an error, never as "no law"
        try:
            res = await driver.execute_query(_Q_SLICE, {"ids": ids}, database_=settings.NEO4J_DATABASE)
        except Exception as e:
            from app.services.llm import classify_llm_error
            raise classify_llm_error(e)
        for rec in res.records:
            a, law = dict(rec["article"]), rec["law"]
            u = used.get(a["article_id"], {})
            articles.append({
                **a,
                "law_label": law_label(law, a.get("law_id")),
                "law_title": (law or {}).get("title_fr") or (law or {}).get("title_ar"),
                "jo_ref": (law or {}).get("jo_ref"),
                "signature_date": (law or {}).get("signature_date"),
                "consolidated": (law or {}).get("consolidated"),
                "amended_by": list(rec["law_amended_by"]),
                "repealed": bool(rec["repealed"]),
                "role": u.get("role", "cited"),
                "clause_ids": u.get("clause_ids", []),
                "replaced": u.get("replaced"),
            })
            edges += [{"from": a["article_id"], "to": e["to"], "type": e["type"]} for e in rec["out"]]
    articles.sort(key=lambda a: ({"retrieved": 0, "referenced": 1}.get(a["role"], 2), a.get("law_id") or "", a.get("number") or 0))
    return {"checked": True, "law_check": law_check, "articles": articles, "edges": edges, "findings": findings}

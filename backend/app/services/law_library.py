"""The law library: per-law source files and their idempotent import into
Neo4j and Qdrant (#24, FR-LAW-04).

A law lives in one YAML file under `app/law_corpus/<jurisdiction>/`. Its
article text is copied from the official Journal Officiel (built with
`services/law_splitter.py`, then reviewed by a person); nothing here writes
or rewrites legal text. The file says how far that review got
(`review.status`), and the import carries it onto every article so the
product can tell a reviewed article from a machine-verified draft.

Import order: embed every article first, so a dead embedder leaves both
stores untouched; then one Neo4j transaction (law, articles, references,
topics, related laws); then replace the law's Qdrant points. Ids are
stable, so re-running a file updates it (and drops articles the file no
longer has) instead of duplicating it.
"""
import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import date as Date
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    FilterSelector,
    MatchValue,
    PayloadSchemaType,
    PointStruct,
    SparseVectorParams,
    VectorParams,
)
from qdrant_client.models import SparseVector as QdrantSparseVector

from app.config import settings
from app.exceptions import LLMTimeout, LLMUnavailable
from app.logger import logger
from app.services import embedding_client
from app.services.law_domains import registry as domain_registry
from app.services.llm import classify_llm_error

DENSE = "dense"
SPARSE = "sparse"
LANGS = ("fr", "ar")
RELATION_KINDS = ("amended_by", "repealed_by", "rectified_by", "implemented_by")
_POINT_NAMESPACE = uuid.UUID("9a4f2d61-3c8e-4f0b-a7d5-61e2b8c4f917")


# --- source file schema -------------------------------------------------------------

class Review(BaseModel):
    # draft: split by machine, not checked · machine_verified: complete and
    # verbatim against the JO extraction · reviewed: checked by a person
    # against the JO PDF (reviewed_by required).
    status: Literal["draft", "machine_verified", "reviewed"] = "draft"
    reviewed_by: Optional[str] = None
    notes: Optional[str] = None

    @model_validator(mode="after")
    def _reviewer_named(self):
        if self.status == "reviewed" and not self.reviewed_by:
            raise ValueError("review.status 'reviewed' needs review.reviewed_by")
        return self


class RelatedLaw(BaseModel):
    kind: Literal["amended_by", "repealed_by", "rectified_by", "implemented_by"]
    law_id: str
    title: Optional[str] = None
    date: Optional[Date] = None


class NumericLimit(BaseModel):
    """A limit the article states, for the rule engine (FR-LAW-07, #26).

    `quote` is the words of the article that state it, copied verbatim, so a
    reviewer can check the reading and the finding can cite it. Topics are
    the rule engine's (services/rule_engine.py LAW_TOPICS)."""
    topic: str
    max: Optional[float] = None
    min: Optional[float] = None
    unit: Literal["day", "week", "month", "year"]
    quote: str
    exceptions: List[str] = []

    @model_validator(mode="after")
    def _has_bound(self):
        if self.max is None and self.min is None:
            raise ValueError(f"numeric limit {self.topic} needs max or min")
        return self


Nature = Literal["imperative", "suppletive"]


class MandatoryElement(BaseModel):
    """Something a contract must contain because this article says so
    (FR-LAW-15). The checklist agent answers present/absent per element;
    a missing one becomes a `missing_mandatory` finding citing `quote`."""
    key: str = Field(pattern=r"^[a-z0-9_]+$")
    element: str  # what must be in the contract, as a reader would say it
    element_ar: Optional[str] = None  # the same, in Arabic, for the UI (FR-LAW-14)
    applies_when: str  # e.g. "one party processes personal data on behalf of the other"
    quote: str  # verbatim from the article: the finding's citation
    quote_ar: Optional[str] = None  # the same passage from the article's Arabic text, verbatim
    categories: List[str] = []  # contract categories it applies to; empty = every contract of the domain

    @field_validator("categories")
    @classmethod
    def _known_categories(cls, v: List[str]) -> List[str]:
        from app.services.segmenter import ContractCategory
        known = {c.value for c in ContractCategory}
        unknown = [c for c in v if c not in known]
        if unknown:
            raise ValueError(f"unknown contract categories {unknown} (known: {sorted(known)})")
        return v


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


class LawArticle(BaseModel):
    number: int = Field(ge=1)
    # "bis", "ter", "bis 1": an article an amending law inserted after
    # `number` (Loi 25-11 adds 41 bis to Loi 18-07).
    suffix: Optional[str] = Field(None, pattern=r"^(bis|ter|quater|quinquies)( \d+)?$")
    # The amending law whose wording text_fr/text_ar now is (the article was
    # rewritten or inserted by it), or that repealed the article. A repealed
    # article stays in the file, out of force, so an old citation of it can
    # still be explained.
    amended_by: Optional[str] = None
    repealed_by: Optional[str] = None
    # The JO issue the wording was published in, when it is not the law's
    # own (an article rewritten or inserted by an amending law).
    source_url_fr: Optional[str] = None
    source_url_ar: Optional[str] = None
    text_fr: Optional[str] = None
    text_ar: Optional[str] = None
    page_fr: Optional[int] = None  # PDF page in the JO issue, for the source link
    page_ar: Optional[int] = None
    refers_to: List[int] = []  # other articles of the same law it cites
    topics: List[str] = []
    numeric_limits: List[NumericLimit] = []
    # imperative (d'ordre public: a contract can't set it aside) or
    # suppletive (applies unless the contract says otherwise, FR-LAW-14).
    # Unset = the law's default_nature.
    nature: Optional[Nature] = None
    # FR-LAW-16: applies whatever law the parties chose (an overriding
    # mandatory rule, e.g. for a party established in Algeria). Set only by
    # the pack's legal reviewer, with the reason, never by a model.
    overriding: bool = False
    overriding_justification: Optional[str] = None
    mandatory_elements: List[MandatoryElement] = []
    needs_review_ar: List[str] = []  # extraction defects the reviewer must fix
    # How to read the article when its two official versions disagree (the
    # texts stay as printed). Goes wherever the text goes: agents, chat, UI.
    reading_note: Optional[str] = None
    # Domains this article also belongs to, beyond its law's (FR-FIELD-01),
    # e.g. a labor-code article on personal data in `data`.
    also_domains: List[str] = []

    @field_validator("also_domains")
    @classmethod
    def _registered_domains(cls, v: List[str]) -> List[str]:
        for slug in v:
            domain_registry().require(slug)
        return v

    @model_validator(mode="after")
    def _has_text(self):
        if not (self.text_fr or self.text_ar):
            raise ValueError(f"article {self.number} has no text")
        if self.overriding and not (self.overriding_justification or "").strip():
            raise ValueError(f"article {self.number}: overriding: true needs the reviewer's overriding_justification")
        for limit in self.numeric_limits:
            if not any(_squash(limit.quote) in _squash(t) for t in (self.text_fr, self.text_ar) if t):
                raise ValueError(f"article {self.number}: numeric limit quote is not in the article text: {limit.quote!r}")
        for el in self.mandatory_elements:
            if not any(_squash(el.quote) in _squash(t) for t in (self.text_fr, self.text_ar) if t):
                raise ValueError(f"article {self.number}: mandatory element {el.key!r} quote is not in the article text: {el.quote!r}")
            if el.quote_ar and _squash(el.quote_ar) not in _squash(self.text_ar or ""):
                raise ValueError(f"article {self.number}: mandatory element {el.key!r} quote_ar is not in the Arabic text: {el.quote_ar!r}")
        return self


def _article_label(self) -> str:
    return f"{self.number} {self.suffix}" if self.suffix else str(self.number)


LawArticle.label = property(_article_label)  # "41 bis": how the JO numbers it


class LawSource(BaseModel):
    law_id: str  # DZ-18-07
    jurisdiction: str = "DZ"
    # Its law domain (app/law_corpus/domains.yaml, FR-FIELD-01): civil,
    # labor, commercial, data…
    domain: str
    kind: str  # loi, ordonnance, decret_executif, ...
    number: str
    title_fr: Optional[str] = None
    title_ar: Optional[str] = None
    signature_date: Optional[Date] = None
    jo_ref: str  # "JO n°34 du 10 juin 2018"
    source_url_fr: Optional[str] = None
    source_url_ar: Optional[str] = None
    corpus_text_id: Optional[str] = None  # SGG id in the JORADP export
    # False until the text is consolidated with its amendments: retrieval
    # must then say which amending laws are not folded in yet.
    consolidated: bool = False
    # Amending laws whose changes are folded into the articles below. Any
    # other `amended_by` relation is pending: its articles are cited with
    # "original text; later amended by …" and `make law-check` lists it.
    amendments_applied: List[str] = []
    # The nature of its articles unless one says otherwise (FR-LAW-14).
    default_nature: Optional[Nature] = None
    relations: List[RelatedLaw] = []
    review: Review = Review()
    articles: List[LawArticle]

    @field_validator("domain")
    @classmethod
    def _registered_domain(cls, v: str) -> str:
        domain_registry().require(v)
        return v

    @field_validator("law_id")
    @classmethod
    def _law_id_format(cls, v: str) -> str:
        if not re.fullmatch(r"[A-Z]{2}-[0-9A-Za-z-]+", v):
            raise ValueError(f"law_id {v!r} must look like DZ-18-07")
        return v

    @model_validator(mode="after")
    def _consistent(self):
        labels = [a.label for a in self.articles]
        dupes = sorted({n for n in labels if labels.count(n) > 1})
        if dupes:
            raise ValueError(f"duplicate article numbers [{', '.join(dupes)}]")
        numbers = [a.number for a in self.articles]
        amending = {r.law_id for r in self.relations if r.kind == "amended_by"}
        repealing = amending | {r.law_id for r in self.relations if r.kind == "repealed_by"}
        unknown = [x for x in self.amendments_applied if x not in amending]
        if unknown:
            raise ValueError(f"amendments_applied {unknown} are not amended_by relations of the law")
        for a in self.articles:
            if a.amended_by and a.amended_by not in self.amendments_applied:
                raise ValueError(f"article {a.label} has the wording of {a.amended_by}, which is not in amendments_applied")
            if a.repealed_by and a.repealed_by not in repealing:
                raise ValueError(f"article {a.label} is repealed by {a.repealed_by}, which is not a relation of the law")
        for lang in LANGS:
            if any(getattr(a, f"text_{lang}") for a in self.articles) and not getattr(self, f"source_url_{lang}"):
                raise ValueError(f"articles have {lang} text but source_url_{lang} is missing (FR-LAW-04)")
        keys = [el.key for a in self.articles for el in a.mandatory_elements]
        if len(keys) != len(set(keys)):
            raise ValueError(f"duplicate mandatory element keys {sorted({k for k in keys if keys.count(k) > 1})}")
        known = set(numbers)
        for a in self.articles:
            unknown = [r for r in a.refers_to if r not in known]
            if unknown:
                raise ValueError(f"article {a.number} refers to unknown articles {unknown}")
        return self


def load_law_file(path: Path) -> LawSource:
    return LawSource.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))


def article_id(law_id: str, number: int, suffix: Optional[str] = None) -> str:
    return f"{law_id}-art-{number}" + (f"-{suffix.replace(' ', '-')}" if suffix else "")


def point_id(law_id: str, number: int, lang: str, version: int = 1, suffix: Optional[str] = None) -> str:
    return str(uuid.uuid5(_POINT_NAMESPACE, f"{article_id(law_id, number, suffix)}:v{version}:{lang}"))


def pending_amendments(law: "LawSource") -> List[str]:
    """Amending laws not folded into the file's text yet."""
    return [r.law_id for r in law.relations if r.kind == "amended_by" and r.law_id not in law.amendments_applied]


def article_source(law: "LawSource", article: "LawArticle", lang: str) -> Optional[str]:
    """The JO PDF the article's wording was published in. An article an
    amending law rewrote has no link in a language whose new wording isn't
    imported: the law's own issue holds the old text."""
    own = getattr(article, f"source_url_{lang}")
    if own or article.amended_by:
        return own
    return getattr(law, f"source_url_{lang}")


def article_in_force(law: "LawSource", article: "LawArticle") -> bool:
    return not article.repealed_by and not any(r.kind == "repealed_by" for r in law.relations)


def article_nature(law: "LawSource", article: "LawArticle") -> Optional[str]:
    return article.nature or law.default_nature


def article_domains(law: "LawSource", article: "LawArticle") -> List[str]:
    """The law's domain first, then the article's extra ones."""
    return [law.domain] + [d for d in article.also_domains if d != law.domain]


def source_link(base: Optional[str], page: Optional[int]) -> Optional[str]:
    return f"{base}#page={page}" if base and page else base


# --- references between articles ------------------------------------------------------

_FR_REF = re.compile(r"\barticles?\s+((?:\d+(?:\s*(?:,|et)\s*)?)+)\s+(?:ci-dessus\s+|ci-dessous\s+)?de la présente loi", re.I)
# The stem, so `المادة`, `للمادة` ("to article") and `بالمادة` all match.
_AR_REF = re.compile(r"(?:مادة|مواد)\s+((?:\d+(?:\s*(?:،|,|و)\s*)?)+)\s+من هذا القانون")


def extract_refs(text: str, lang: str, own_number: int) -> List[int]:
    """Articles of the same law that `text` cites ("article 43 de la présente
    loi" / "المادة 43 من هذا القانون"). Deterministic; the reviewer can add
    or remove references in the source file."""
    pattern = _FR_REF if lang == "fr" else _AR_REF
    found = {int(n) for m in pattern.finditer(text.replace("ّ", "")) for n in re.findall(r"\d+", m.group(1))}
    return sorted(found - {own_number})


# --- import ------------------------------------------------------------------------------

@dataclass
class Passage:
    point_id: str
    article_id: str
    number: int
    lang: str
    text: str
    payload: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ImportReport:
    law_id: str
    articles: int = 0
    points: int = 0
    dense_only: int = 0
    references: int = 0
    review_status: str = "draft"


def passages(law: LawSource) -> List[Passage]:
    out = []
    for a in law.articles:
        for lang in LANGS:
            text = getattr(a, f"text_{lang}")
            if not text:
                continue
            out.append(Passage(
                point_id=point_id(law.law_id, a.number, lang, suffix=a.suffix),
                article_id=article_id(law.law_id, a.number, a.suffix),
                number=a.number,
                lang=lang,
                text=text,
                payload={
                    "article_id": article_id(law.law_id, a.number, a.suffix),
                    "law_id": law.law_id,
                    "number": a.number,
                    "label": a.label,
                    "version": 1,
                    "jurisdiction": law.jurisdiction,
                    "lang": lang,
                    "in_force": article_in_force(law, a),
                    "wording_of": a.amended_by,
                    "topics": a.topics,
                    "domains": article_domains(law, a),
                    "nature": article_nature(law, a),
                    "overriding": a.overriding,
                    "text": text,
                    "law_title": getattr(law, f"title_{lang}"),
                    "law_kind": law.kind,
                    "law_number": law.number,
                    "jo_ref": law.jo_ref,
                    "source_url": source_link(article_source(law, a, lang), getattr(a, f"page_{lang}")),
                    "review_status": law.review.status,
                    "needs_review": a.needs_review_ar if lang == "ar" else [],
                    "reading_note": a.reading_note,
                    "consolidated": law.consolidated,
                    "amended_by": pending_amendments(law),
                    "embed_model": settings.EMBED_MODEL,
                },
            ))
    return out


async def _embed(texts: List[str], batch: int = 32) -> Tuple[List[List[float]], Optional[List[Any]]]:
    dense: List[List[float]] = []
    sparse: Optional[List[Any]] = []
    for i in range(0, len(texts), batch):
        chunk = texts[i : i + batch]
        dense.extend(await embedding_client.embed_dense(chunk))
        if sparse is None:
            continue
        try:
            got = await embedding_client.embed_sparse(chunk)
        except (LLMUnavailable, LLMTimeout) as e:
            logger.warning("[law-import] sparse embedder unavailable (%s): importing dense-only", e.message)
            got = None
        if got is None:
            sparse = None
        else:
            sparse.extend(got)
    return dense, sparse


# Cypher. Relationship types can't be parameters, so each related-law kind has
# its own fixed statement (no string building from file content).
_Q_LAW = """
MERGE (j:Jurisdiction {code: $jurisdiction})
MERGE (l:Law {law_id: $law_id})
SET l += $props, l.stub = false
MERGE (l)-[:IN]->(j)
WITH l
OPTIONAL MATCH (l)-[old:IN_DOMAIN]->(:Domain)
DELETE old
WITH l
MERGE (d:Domain {slug: $domain})
MERGE (l)-[:IN_DOMAIN]->(d)
"""
_Q_DROP_REMOVED = """
MATCH (:Law {law_id: $law_id})-[:HAS_ARTICLE]->(a:Article)
WHERE NOT a.article_id IN $article_ids
DETACH DELETE a
"""
_Q_ARTICLES = """
UNWIND $articles AS art
MERGE (a:Article {article_id: art.article_id})
SET a += art.props
WITH a
MATCH (l:Law {law_id: $law_id})
MERGE (l)-[:HAS_ARTICLE]->(a)
"""
_Q_RESET_EDGES = """
MATCH (:Law {law_id: $law_id})-[:HAS_ARTICLE]->(:Article)-[r:REFERS_TO|COVERS|REPEALED_BY]->()
DELETE r
"""
_Q_ARTICLE_REPEALS = """
UNWIND $repeals AS rep
MATCH (a:Article {article_id: rep.article_id})
MERGE (o:Law {law_id: rep.law_id})
ON CREATE SET o.stub = true
MERGE (a)-[:REPEALED_BY]->(o)
"""
_Q_REFS = """
UNWIND $refs AS ref
MATCH (a:Article {article_id: ref.src}), (b:Article {article_id: ref.dst})
MERGE (a)-[:REFERS_TO]->(b)
"""
_Q_TOPICS = """
UNWIND $topics AS t
MERGE (tp:Topic {key: t.key})
WITH tp, t
MATCH (a:Article {article_id: t.article_id})
MERGE (a)-[:COVERS]->(tp)
"""
_Q_RESET_RELATIONS = """
MATCH (:Law {law_id: $law_id})-[r:AMENDED_BY|REPEALED_BY|RECTIFIED_BY|IMPLEMENTED_BY]->()
DELETE r
"""
_Q_RELATION = {
    kind: f"""
UNWIND $related AS rel
MERGE (o:Law {{law_id: rel.law_id}})
ON CREATE SET o.stub = true, o.title = rel.title
WITH o, rel
MATCH (l:Law {{law_id: $law_id}})
MERGE (l)-[r:{kind.upper()}]->(o)
SET r.date = rel.date
"""
    for kind in RELATION_KINDS
}


def graph_statements(law: LawSource) -> List[Tuple[str, Dict[str, Any]]]:
    """Every Cypher statement (with parameters) the import runs, in order."""
    law_props = {
        "jurisdiction": law.jurisdiction, "kind": law.kind, "number": law.number,
        "title_fr": law.title_fr, "title_ar": law.title_ar,
        "signature_date": law.signature_date.isoformat() if law.signature_date else None,
        "domain": law.domain,
        "jo_ref": law.jo_ref, "source_url_fr": law.source_url_fr, "source_url_ar": law.source_url_ar,
        "corpus_text_id": law.corpus_text_id, "consolidated": law.consolidated,
        "amendments_applied": law.amendments_applied,
        "review_status": law.review.status, "reviewed_by": law.review.reviewed_by,
    }
    articles = [
        {
            "article_id": article_id(law.law_id, a.number, a.suffix),
            "props": {
                "law_id": law.law_id, "number": a.number, "label": a.label, "version": 1,
                "in_force": article_in_force(law, a), "wording_of": a.amended_by,
                "domains": article_domains(law, a),
                "text_fr": a.text_fr, "text_ar": a.text_ar,
                "source_url_fr": source_link(article_source(law, a, "fr"), a.page_fr),
                "source_url_ar": source_link(article_source(law, a, "ar"), a.page_ar),
                "review_status": law.review.status, "needs_review_ar": a.needs_review_ar,
                "reading_note": a.reading_note,
                # Neo4j properties can't hold maps: the rule engine reads it back as JSON.
                "numeric_limits_json": json.dumps([lim.model_dump() for lim in a.numeric_limits], ensure_ascii=False)
                if a.numeric_limits else None,
                "nature": article_nature(law, a),
                "overriding": a.overriding,
                "mandatory_elements_json": json.dumps([el.model_dump() for el in a.mandatory_elements], ensure_ascii=False)
                if a.mandatory_elements else None,
            },
        }
        for a in law.articles
    ]
    refs = [
        {"src": article_id(law.law_id, a.number, a.suffix), "dst": article_id(law.law_id, r)}
        for a in law.articles for r in a.refers_to
    ]
    topics = [{"article_id": article_id(law.law_id, a.number, a.suffix), "key": t} for a in law.articles for t in a.topics]
    # An article repealed by an amending law points at it, so retrieval and
    # the checklist drop it like an article of a repealed law (FR-LAW-05).
    repeals = [
        {"article_id": article_id(law.law_id, a.number, a.suffix), "law_id": a.repealed_by}
        for a in law.articles if a.repealed_by
    ]
    base = {"law_id": law.law_id}
    statements = [
        (_Q_LAW, {**base, "jurisdiction": law.jurisdiction, "domain": law.domain, "props": law_props}),
        (_Q_DROP_REMOVED, {**base, "article_ids": [a["article_id"] for a in articles]}),
        (_Q_ARTICLES, {**base, "articles": articles}),
        (_Q_RESET_EDGES, base),
        (_Q_REFS, {**base, "refs": refs}),
        (_Q_TOPICS, {**base, "topics": topics}),
        (_Q_ARTICLE_REPEALS, {**base, "repeals": repeals}),
        (_Q_RESET_RELATIONS, base),
    ]
    for kind in RELATION_KINDS:
        related = [
            {"law_id": r.law_id, "title": r.title, "date": r.date.isoformat() if r.date else None}
            for r in law.relations if r.kind == kind
        ]
        if related:
            statements.append((_Q_RELATION[kind], {**base, "related": related}))
    return statements


async def ensure_law_collection(client: AsyncQdrantClient, name: Optional[str] = None) -> str:
    name = name or settings.LAW_COLLECTION
    existing = await client.get_collections()
    if name not in [c.name for c in existing.collections]:
        await client.create_collection(
            collection_name=name,
            vectors_config={DENSE: VectorParams(size=settings.EMBED_DIM, distance=Distance.COSINE)},
            sparse_vectors_config={SPARSE: SparseVectorParams()},
        )
    # Every time (idempotent): a collection made before a field existed,
    # e.g. `domains` (#48), gets its index on the next import.
    for field_name, schema in [
        ("law_id", PayloadSchemaType.KEYWORD),
        ("article_id", PayloadSchemaType.KEYWORD),
        ("jurisdiction", PayloadSchemaType.KEYWORD),
        ("lang", PayloadSchemaType.KEYWORD),
        ("in_force", PayloadSchemaType.BOOL),
        ("topics", PayloadSchemaType.KEYWORD),
        ("domains", PayloadSchemaType.KEYWORD),
        ("overriding", PayloadSchemaType.BOOL),  # FR-LAW-16 partial coverage
    ]:
        await client.create_payload_index(collection_name=name, field_name=field_name, field_schema=schema)
    return name


async def import_law(law: LawSource, qdrant: AsyncQdrantClient, graph: Any, collection: Optional[str] = None) -> ImportReport:
    """Write one law to Neo4j (`graph` is the async driver) and Qdrant."""
    items = passages(law)
    dense, sparse = await _embed([p.text for p in items])  # before any write

    async def write(tx):
        for query, params in graph_statements(law):
            await tx.run(query, params)

    try:
        async with graph.session(database=settings.NEO4J_DATABASE) as session:
            await session.execute_write(write)
    except Exception as e:
        raise classify_llm_error(e)

    collection = await ensure_law_collection(qdrant, collection)
    points = []
    for i, p in enumerate(items):
        vector: Dict[str, Any] = {DENSE: dense[i]}
        if sparse is not None and sparse[i].indices:
            vector[SPARSE] = QdrantSparseVector(indices=sparse[i].indices, values=sparse[i].values)
        points.append(PointStruct(id=p.point_id, vector=vector, payload={**p.payload, "has_sparse": SPARSE in vector}))
    try:
        await qdrant.delete(
            collection_name=collection,
            points_selector=FilterSelector(filter=Filter(must=[FieldCondition(key="law_id", match=MatchValue(value=law.law_id))])),
        )
        for i in range(0, len(points), 128):
            await qdrant.upsert(collection_name=collection, points=points[i : i + 128])
    except Exception as e:
        raise classify_llm_error(e)

    return ImportReport(
        law_id=law.law_id,
        articles=len(law.articles),
        points=len(points),
        dense_only=sum(1 for p in points if SPARSE not in p.vector),
        references=sum(len(a.refers_to) for a in law.articles),
        review_status=law.review.status,
    )

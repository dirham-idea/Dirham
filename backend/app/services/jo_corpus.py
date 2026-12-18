"""The Journal Officiel (JORADP) corpus in Qdrant (#41, FR-LAW-01/02).

Loads the team's no-OCR JORADP export (`out/`: index_fr, index_ar,
fulltext_fr, fulltext_ar JSONL) into `settings.JO_COLLECTION` as bge-m3
dense + sparse vectors, and searches it.

What the data needs, measured on the real files rather than the export's
README:
- Arabic records carry no `text_type`, and the Arabic index no `relations`
  (only free-text `relations_raw`). Both come from the French index through
  `text_id`, the SGG id shared by every file.
- Relation kinds are `amended_by`, `repealed_by`, `rectified_by` and
  `implemented_by`.
- Some Arabic lines are spelled backwards by the PDF extraction; they are
  repaired for embedding (services/arabic_text.py) and the original kept.

Sized for the 8 GB prod VPS: ~480k × 1024 float32 is ~2 GB, so the dense
vectors and the payload live on disk and only int8-quantized vectors (~0.5 GB)
stay in RAM.
"""
import asyncio
import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Awaitable, Callable, Dict, Iterator, List, Optional, Tuple

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PayloadSchemaType,
    PointStruct,
    Range,
    ScalarQuantization,
    ScalarQuantizationConfig,
    ScalarType,
    SparseIndexParams,
    SparseVectorParams,
    VectorParams,
)
from qdrant_client.models import SparseVector as QdrantSparseVector

from app.config import settings
from app.exceptions import LLMTimeout, LLMUnavailable
from app.logger import logger
from app.services import embedding_client, retrieval
from app.services.arabic_text import repair_reversed_arabic
from app.services.llm import classify_llm_error

DENSE = "dense"
SPARSE = "sparse"

# The export README's ingestion order: most value first.
FILE_ORDER = ["index_fr", "fulltext_fr", "fulltext_ar", "index_ar"]
# Record counts from the export README (sommaire pages included).
EXPECTED_RECORDS = {"index_fr": 119_675, "index_ar": 115_526, "fulltext_fr": 184_156, "fulltext_ar": 64_249}
RELATION_KINDS = ("amended_by", "repealed_by", "rectified_by", "implemented_by")

_POINT_NAMESPACE = uuid.UUID("5d3a8c47-2f0e-4b8e-9b51-7c1f0e6a4d92")


def point_id(record_id: str) -> str:
    return str(uuid.uuid5(_POINT_NAMESPACE, record_id))


# --- French index metadata, joined into every record by text_id ---------------

@dataclass(frozen=True)
class TextMeta:
    text_type: Optional[str]
    number: Optional[str]
    signature_date: Optional[str]
    authority: Optional[str]
    relations: Tuple[Tuple[str, Optional[str], Optional[str]], ...]  # (kind, text_id, issue_id)


def meta_from_index_fr(record: dict) -> TextMeta:
    relations = tuple(
        (r.get("kind"), r.get("text_id"), r.get("issue_id"))
        for r in record.get("relations") or []
        if r.get("kind") in RELATION_KINDS
    )
    return TextMeta(
        text_type=record.get("text_type"),
        number=record.get("number"),
        signature_date=record.get("signature_date"),
        authority=record.get("authority"),
        relations=relations,
    )


def iter_jsonl(path: Path, start_after: int = 0) -> Iterator[Tuple[int, dict]]:
    """(line number, record) for each line, streamed: the files are 110–340 MB."""
    with path.open(encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            if line_no <= start_after or not line.strip():
                continue
            yield line_no, json.loads(line)


def load_text_meta(index_fr: Path) -> Dict[str, TextMeta]:
    meta: Dict[str, TextMeta] = {}
    for _, record in iter_jsonl(index_fr):
        if record.get("text_id"):
            meta[record["text_id"]] = meta_from_index_fr(record)
    return meta


# --- one record -> one point ---------------------------------------------------

@dataclass
class Prepared:
    id: str
    point_id: str
    embed_text: str
    payload: Dict[str, Any]
    repaired_lines: int = 0


def prepare(record: dict, text_meta: Dict[str, TextMeta]) -> Optional[Prepared]:
    """Build the text to embed and the payload, or None for a record that
    should not be indexed (table-of-contents pages, empty text)."""
    if record.get("is_sommaire"):
        return None
    raw = (record.get("text") or "").strip()
    if not raw:
        return None

    edition = record.get("edition")
    text, repaired = (repair_reversed_arabic(raw) if edition == "ar" else (raw, 0))
    kind = record.get("kind")
    text_id = record.get("text_id")
    meta = text_meta.get(text_id) if text_id else None

    if kind == "fulltext_chunk":
        heading, title = record.get("text_heading"), record.get("text_title")
        embed_text = f"{heading or ''} — {title or ''}\n{text}" if text_id else text
    else:
        heading, title = record.get("heading"), record.get("title")
        embed_text = text

    relations = meta.relations if meta else ()
    payload: Dict[str, Any] = {
        "id": record["id"],
        "kind": kind,
        "edition": edition,
        "year": record.get("year"),
        "issue_id": record.get("issue_id"),
        "issue_number": record.get("issue_number"),
        "issue_date": record.get("issue_date"),
        "text_id": text_id,
        "text_type": record.get("text_type") or (meta.text_type if meta else None),
        "number": record.get("number") or (meta.number if meta else None),
        "signature_date": record.get("signature_date") or (meta.signature_date if meta else None),
        "authority": record.get("authority") or (meta.authority if meta else None),
        "heading": heading,
        "title": title,
        "printed_page": record.get("printed_page"),
        "pdf_page": record.get("pdf_page"),
        "chunk_index": record.get("chunk_index"),
        "text_id_basis": record.get("text_id_basis"),
        "source_url": record.get("source_url"),
        # The original is what a citation may quote; the repaired text is only
        # what was embedded, and is stored so a reader can see both.
        "text": raw,
        "text_repaired": text if repaired else None,
        "ar_lines_repaired": repaired,
        "relations": [{"kind": k, "text_id": t, "issue_id": i} for k, t, i in relations],
        "amended": any(k == "amended_by" for k, _, _ in relations),
        "repealed": any(k == "repealed_by" for k, _, _ in relations),
        "embed_model": settings.EMBED_MODEL,
    }
    return Prepared(record["id"], point_id(record["id"]), embed_text, payload, repaired)


# --- collection ------------------------------------------------------------------

async def ensure_collection(client: AsyncQdrantClient, name: Optional[str] = None) -> str:
    name = name or settings.JO_COLLECTION
    existing = await client.get_collections()
    if name in [c.name for c in existing.collections]:
        return name
    await client.create_collection(
        collection_name=name,
        vectors_config={DENSE: VectorParams(size=settings.EMBED_DIM, distance=Distance.COSINE, on_disk=True)},
        sparse_vectors_config={SPARSE: SparseVectorParams(index=SparseIndexParams(on_disk=True))},
        quantization_config=ScalarQuantization(
            scalar=ScalarQuantizationConfig(type=ScalarType.INT8, quantile=0.99, always_ram=True)
        ),
        on_disk_payload=True,
    )
    for field_name, schema in [
        ("kind", PayloadSchemaType.KEYWORD),
        ("edition", PayloadSchemaType.KEYWORD),
        ("text_id", PayloadSchemaType.KEYWORD),
        ("text_type", PayloadSchemaType.KEYWORD),
        ("issue_id", PayloadSchemaType.KEYWORD),
        ("year", PayloadSchemaType.INTEGER),
        ("repealed", PayloadSchemaType.BOOL),
    ]:
        await client.create_payload_index(collection_name=name, field_name=field_name, field_schema=schema)
    logger.info("[jo] created Qdrant collection %s (dense on disk + int8 in RAM, sparse)", name)
    return name


# --- ingestion -------------------------------------------------------------------

class Checkpoint:
    """Last line written per file, so an interrupted run resumes instead of
    re-embedding (re-running from scratch is safe too: ids are stable)."""

    def __init__(self, path: Optional[Path]):
        self.path = path
        self.done: Dict[str, int] = {}
        if path and path.exists():
            self.done = json.loads(path.read_text())

    def line(self, file_key: str) -> int:
        return self.done.get(file_key, 0)

    def save(self, file_key: str, line_no: int) -> None:
        self.done[file_key] = line_no
        if self.path:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.done))
            tmp.replace(self.path)


@dataclass
class FileReport:
    file: str
    read: int = 0
    skipped: int = 0
    written: int = 0
    repaired_lines: int = 0
    resumed_after_line: int = 0


async def with_retry(
    fn: Callable[[], Awaitable[Any]],
    attempts: int = 4,
    base_delay: float = 2.0,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> Any:
    """Retry an embedder call with exponential backoff on outages/timeouts;
    the last failure is raised (the checkpoint then points at the last batch
    that was actually written)."""
    for attempt in range(1, attempts + 1):
        try:
            return await fn()
        except (LLMUnavailable, LLMTimeout) as e:
            if attempt == attempts:
                raise
            delay = base_delay * 2 ** (attempt - 1)
            logger.warning("[jo] embedder failed (%s), retry %d/%d in %.0fs", e.message, attempt, attempts - 1, delay)
            await sleep(delay)


async def _write_batch(client: AsyncQdrantClient, collection: str, batch: List[Prepared]) -> None:
    texts = [p.embed_text for p in batch]

    async def embed():
        dense = await embedding_client.embed_dense(texts)
        sparse = await embedding_client.embed_sparse(texts)
        return dense, sparse

    dense, sparse = await with_retry(embed)
    points = []
    for i, p in enumerate(batch):
        vector: dict = {DENSE: dense[i]}
        if sparse is not None and sparse[i].indices:
            vector[SPARSE] = QdrantSparseVector(indices=sparse[i].indices, values=sparse[i].values)
        points.append(PointStruct(id=p.point_id, vector=vector, payload={**p.payload, "has_sparse": SPARSE in vector}))
    try:
        await client.upsert(collection_name=collection, points=points)
    except Exception as e:
        raise classify_llm_error(e)


async def ingest_file(
    client: AsyncQdrantClient,
    collection: str,
    path: Path,
    file_key: str,
    text_meta: Dict[str, TextMeta],
    checkpoint: Checkpoint,
    batch_size: int = 64,
    limit: Optional[int] = None,
) -> FileReport:
    report = FileReport(file=file_key, resumed_after_line=checkpoint.line(file_key))
    batch: List[Prepared] = []
    last_line = report.resumed_after_line

    async def flush():
        nonlocal batch
        if batch:
            await _write_batch(client, collection, batch)
            report.written += len(batch)
            checkpoint.save(file_key, last_line)
            batch = []

    for line_no, record in iter_jsonl(path, start_after=report.resumed_after_line):
        if limit is not None and report.written + len(batch) >= limit:
            break
        report.read += 1
        last_line = line_no
        prepared = prepare(record, text_meta)
        if prepared is None:
            report.skipped += 1
            continue
        report.repaired_lines += prepared.repaired_lines
        batch.append(prepared)
        if len(batch) >= batch_size:
            await flush()
    await flush()
    if limit is None:
        # every remaining line was read, even trailing skipped ones
        checkpoint.save(file_key, last_line)
    return report


# --- search ------------------------------------------------------------------------

@dataclass
class JoHit:
    text_id: Optional[str]
    score: float
    kind: str
    edition: str
    year: Optional[int]
    text_type: Optional[str]
    heading: Optional[str]
    title: Optional[str]
    source_url: Optional[str]
    snippet: str
    amended_by: List[str] = field(default_factory=list)
    repealed_by: List[str] = field(default_factory=list)


def group_hits(points: List[Any], limit: int) -> List[JoHit]:
    """One hit per legal text (the best-scoring chunk or index entry), with
    the amend/repeal warnings carried from the French index."""
    best: Dict[str, Any] = {}
    for p in points:
        key = p.payload.get("text_id") or f"record:{p.payload.get('id')}"
        if key not in best or p.score > best[key].score:
            best[key] = p
    hits = []
    for p in sorted(best.values(), key=lambda p: p.score, reverse=True)[:limit]:
        pl = p.payload
        relations = pl.get("relations") or []
        hits.append(
            JoHit(
                text_id=pl.get("text_id"),
                score=p.score,
                kind=pl.get("kind"),
                edition=pl.get("edition"),
                year=pl.get("year"),
                text_type=pl.get("text_type"),
                heading=pl.get("heading"),
                title=pl.get("title"),
                source_url=pl.get("source_url"),
                snippet=(pl.get("text_repaired") or pl.get("text") or "")[:400],
                amended_by=[r["text_id"] for r in relations if r["kind"] == "amended_by" and r.get("text_id")],
                repealed_by=[r["text_id"] for r in relations if r["kind"] == "repealed_by" and r.get("text_id")],
            )
        )
    return hits


def build_filter(
    edition: Optional[str] = None,
    kind: Optional[str] = None,
    year_from: Optional[int] = None,
    year_to: Optional[int] = None,
    exclude_repealed: bool = False,
) -> Optional[Filter]:
    must: list = []
    if edition:
        must.append(FieldCondition(key="edition", match=MatchValue(value=edition)))
    if kind:
        must.append(FieldCondition(key="kind", match=MatchValue(value=kind)))
    if year_from is not None or year_to is not None:
        must.append(FieldCondition(key="year", range=Range(gte=year_from, lte=year_to)))
    must_not = [FieldCondition(key="repealed", match=MatchValue(value=True))] if exclude_repealed else []
    return Filter(must=must, must_not=must_not) if (must or must_not) else None


def _rerank_passage(point: Any) -> str:
    pl = point.payload
    body = pl.get("text_repaired") or pl.get("text") or ""
    return f"{pl.get('heading') or ''} — {pl.get('title') or ''}\n{body}"


async def search_jo(
    client: AsyncQdrantClient,
    query: str,
    limit: int = 10,
    collection: Optional[str] = None,
    **filters: Any,
) -> List[JoHit]:
    """Hybrid search + rerank (services/retrieval.py, #22), grouped by legal
    text. Several chunks of one text collapse into one hit, so the candidate
    pool is deeper than `limit`."""
    found = await retrieval.retrieve(
        client,
        collection or settings.JO_COLLECTION,
        query,
        text_of=_rerank_passage,
        query_filter=build_filter(**filters),
        top_k=limit * 4,
        candidates=max(settings.RETRIEVAL_CANDIDATES, limit * 4),
    )
    scored = [SimpleNamespace(score=h.score, payload=h.point.payload) for h in found.hits]
    return group_hits(scored, limit)

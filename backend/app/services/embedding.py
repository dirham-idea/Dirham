"""Policy clause index in Qdrant: bge-m3 dense + sparse vectors (FR-LAW-01).

Each policy clause is one point in `settings.POLICY_COLLECTION` with a named
`dense` vector (EMBED_DIM, cosine) and, when the provider has a sparse head
(Brev), a named `sparse` lexical vector. Point ids are derived from
template_id + clause_id, and a template's old points are deleted before its
new ones are written, so re-embedding replaces instead of duplicating.

Embedding failures raise typed LLM errors (FR-AI-04): an unreachable
embedder must never read as "no matching policy clauses" (NFR-01).
"""
import uuid
from typing import Any, List, Optional

from pydantic import BaseModel
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    FilterSelector,
    MatchAny,
    MatchValue,
    PayloadSchemaType,
    PointStruct,
    SparseVectorParams,
    VectorParams,
)
from qdrant_client.models import SparseVector as QdrantSparseVector

from app.config import settings
from app.dto.policy import ClauseResponse
from app.exceptions import LLMTimeout, LLMUnavailable
from app.logger import logger
from app.models.policy import Template
from app.services import embedding_client, retrieval
from app.services.llm import classify_llm_error

DENSE = "dense"
SPARSE = "sparse"
LEGACY_COLLECTION = "template_clauses_1"

# Fixed namespace: the same (template, clause) always maps to the same point.
_POINT_NAMESPACE = uuid.UUID("0b6f5c1e-6a57-4f43-9c1e-2a1d3c9e7d21")


def clause_point_id(template_id: str, clause_id: str) -> str:
    return str(uuid.uuid5(_POINT_NAMESPACE, f"{template_id}:{clause_id}"))


def clause_embed_text(title: str, text: str) -> str:
    return f"{title}\n{text}"


def _template_filter(template_id: str) -> Filter:
    return Filter(must=[FieldCondition(key="template_id", match=MatchValue(value=template_id))])


class ResponseSchema(BaseModel):
    success: bool
    message: str
    data: Optional[Any] = None


class TextDocumentProcessor:
    qdrant: Optional[AsyncQdrantClient] = None
    collection_name: Optional[str] = None

    @staticmethod
    async def init(client: AsyncQdrantClient, collection_name: Optional[str] = None) -> None:
        name = collection_name or settings.POLICY_COLLECTION
        TextDocumentProcessor.qdrant = client
        TextDocumentProcessor.collection_name = name

        existing = await client.get_collections()
        if name not in [c.name for c in existing.collections]:
            await client.create_collection(
                collection_name=name,
                vectors_config={DENSE: VectorParams(size=settings.EMBED_DIM, distance=Distance.COSINE)},
                # bge-m3 lexical weights are already learned term weights,
                # so no IDF modifier on top.
                sparse_vectors_config={SPARSE: SparseVectorParams()},
            )
            await client.create_payload_index(
                collection_name=name, field_name="template_id", field_schema=PayloadSchemaType.KEYWORD
            )
            logger.info("[embedding] created Qdrant collection %s (dense %d + sparse)", name, settings.EMBED_DIM)

    @staticmethod
    def _require_client() -> AsyncQdrantClient:
        if TextDocumentProcessor.qdrant is None or TextDocumentProcessor.collection_name is None:
            raise LLMUnavailable("The policy index is not initialized (TextDocumentProcessor.init was not called)")
        return TextDocumentProcessor.qdrant

    @staticmethod
    async def build_points(template: Template) -> List[PointStruct]:
        template_id = str(template.id)
        clauses = list(template.clauses)
        if not clauses:
            return []
        texts = [clause_embed_text(c.title, c.text) for c in clauses]

        dense = await embedding_client.embed_dense(texts)
        try:
            sparse = await embedding_client.embed_sparse(texts)
        except (LLMUnavailable, LLMTimeout) as e:
            # Dense still works (it falls back to Ollama); store dense-only,
            # flag it in the payload so `make policies-reindex` can repair it,
            # and say so rather than pretend the lexical index is complete.
            logger.warning("[embedding] sparse vectors unavailable for template %s, stored dense only: %s", template_id, e.message)
            sparse = None

        points: List[PointStruct] = []
        for i, clause in enumerate(clauses):
            vector: dict = {DENSE: dense[i]}
            if sparse is not None and sparse[i].indices:
                vector[SPARSE] = QdrantSparseVector(indices=sparse[i].indices, values=sparse[i].values)
            points.append(
                PointStruct(
                    id=clause_point_id(template_id, clause.clause_id),
                    vector=vector,
                    payload={
                        "template_id": template_id,
                        "clause_id": clause.clause_id,
                        "title": clause.title,
                        "text": clause.text,
                        "country": template.country,
                        "policy_type": template.policy_type,
                        "version": template.version,
                        "status": template.status.value,
                        "embed_model": settings.EMBED_MODEL,
                        "has_sparse": SPARSE in vector,
                    },
                )
            )
        return points

    @staticmethod
    async def embed_template(template: Template) -> ResponseSchema:
        """(Re-)index every clause of a template. Raises a typed LLM error if
        the embedder is unreachable; the old points are only removed once the
        new vectors exist, so a failure leaves the previous index intact."""
        client = TextDocumentProcessor._require_client()
        points = await TextDocumentProcessor.build_points(template)
        try:
            await client.delete(
                collection_name=TextDocumentProcessor.collection_name,
                points_selector=FilterSelector(filter=_template_filter(str(template.id))),
            )
            if points:
                await client.upsert(collection_name=TextDocumentProcessor.collection_name, points=points)
        except Exception as e:
            raise classify_llm_error(e)
        logger.info("[embedding] indexed template %s: %d clauses", template.id, len(points))
        dense_only = sum(1 for p in points if not p.payload["has_sparse"])
        return ResponseSchema(
            success=True,
            message="Template embedded successfully",
            data={"clauses_count": len(points), "dense_only": dense_only},
        )

    @staticmethod
    async def delete_template(template_id: str) -> None:
        client = TextDocumentProcessor._require_client()
        try:
            await client.delete(
                collection_name=TextDocumentProcessor.collection_name,
                points_selector=FilterSelector(filter=_template_filter(template_id)),
            )
        except Exception as e:
            raise classify_llm_error(e)

    @staticmethod
    async def _search(query_text: str, top_k: Optional[int], query_filter: Optional[Filter]) -> List[ClauseResponse]:
        """Hybrid search + rerank + threshold (services/retrieval.py, #22).
        `score` is the reranker's relevance when reranked, else the fused one."""
        client = TextDocumentProcessor._require_client()
        found = await retrieval.retrieve(
            client,
            TextDocumentProcessor.collection_name,
            query_text,
            text_of=lambda p: clause_embed_text(str(p.payload.get("title", "")), str(p.payload.get("text", ""))),
            query_filter=query_filter,
            top_k=top_k,
        )
        if found.all_below_threshold:
            logger.info(
                "[policies] none of %d candidate clauses scored >= %.2f for this query",
                found.candidates, settings.RETRIEVAL_MIN_SCORE,
            )
        return [
            ClauseResponse(
                clause_id=str(h.point.payload.get("clause_id", h.point.id)),
                template_id=str(h.point.payload.get("template_id", "")),
                title=str(h.point.payload.get("title", "")),
                text=str(h.point.payload.get("text", "")),
                score=h.score,
                country=str(h.point.payload.get("country", "")),
                policy_type=str(h.point.payload.get("policy_type", "")),
                version=int(h.point.payload.get("version") or 0),
            )
            for h in found.hits
        ]

    @staticmethod
    async def retrieve_policies(document_text: str, top_k: Optional[int] = None) -> ResponseSchema:
        """Search every indexed policy clause for ones similar to the text."""
        data = await TextDocumentProcessor._search(document_text, top_k, None)
        return ResponseSchema(success=True, message="Policies retrieved successfully", data=data)

    @staticmethod
    async def count_clauses_by_template_ids(template_ids: List[str]) -> int:
        """How many clauses of the given templates are indexed."""
        if not template_ids:
            return 0
        client = TextDocumentProcessor._require_client()
        query_filter = Filter(must=[FieldCondition(key="template_id", match=MatchAny(any=template_ids))])
        found = await client.count(TextDocumentProcessor.collection_name, count_filter=query_filter, exact=True)
        return found.count

    @staticmethod
    async def retrieve_clauses_by_template_ids(
        template_ids: List[str], document_text: str, top_k: Optional[int] = None
    ) -> ResponseSchema:
        """Search only the clauses of the given templates."""
        if not template_ids:
            return ResponseSchema(success=True, message="No templates selected", data=[])
        query_filter = Filter(must=[FieldCondition(key="template_id", match=MatchAny(any=template_ids))])
        data = await TextDocumentProcessor._search(document_text, top_k, query_filter)
        return ResponseSchema(success=True, message="Policies retrieved successfully", data=data)

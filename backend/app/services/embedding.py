from typing import Any, List, Optional
import uuid
from qdrant_client import AsyncQdrantClient
from ollama import Client as OllamaClient
from app.config import settings
from qdrant_client.models import PointStruct
from pydantic import BaseModel
from app.dto.policy import ClauseResponse
from app.models.policy import Template
from qdrant_client.models import VectorParams, Distance, Filter, FieldCondition, MatchAny


EMBEDDING_VECTOR_SIZE = 768

ollama_client = OllamaClient(host=settings.OLLAMA_BASE_URL)


def _embed(text: str) -> List[float]:
    response = ollama_client.embeddings(model=settings.OLLAMA_EMBED_MODEL, prompt=text)
    return response["embedding"]


class ResponseSchema(BaseModel):
    success: bool
    message: str
    data: Optional[Any] = None


class TextDocumentProcessor:
    qdrant: Optional[AsyncQdrantClient] = None
    embed_client: Optional[Any] = None
    collection_name: Optional[str] = None

    @staticmethod
    async def init(client: AsyncQdrantClient, collection_name: str = "template_clauses_1", vector_size: int = EMBEDDING_VECTOR_SIZE) -> None:
        TextDocumentProcessor.qdrant = client
        TextDocumentProcessor.embed_client = ollama_client
        TextDocumentProcessor.collection_name = collection_name
        print("[DEBUG] TextDocumentProcessor initialized")

        existing_collections = await TextDocumentProcessor.qdrant.get_collections()
        if collection_name not in [c.name for c in existing_collections.collections]:
            print(f"[DEBUG] Collection '{collection_name}' not found, creating...")
            await TextDocumentProcessor.qdrant.create_collection(
                collection_name=collection_name,
                vectors_config=VectorParams(
                    size=vector_size,
                    distance=Distance.COSINE
                )
            )
            print(f"[DEBUG] Collection '{collection_name}' created")
        else:
            print(f"[DEBUG] Collection '{collection_name}' already exists")
    @staticmethod
    async def embed_template(template: Template) -> ResponseSchema:
        if TextDocumentProcessor.qdrant is None or TextDocumentProcessor.embed_client is None:
            print("[DEBUG] Clients not initialized")
            return ResponseSchema(success=False, message="Clients not initialized", data=None)

        try:
            texts: List[str] = []
            metadata: List[dict] = []

            for clause in template.clauses:
                text = f"{clause.title}\n{clause.text}"
                texts.append(text)
                metadata.append({
                    "template_id": str(template.id),
                    "clause_id": clause.clause_id or str(uuid.uuid4()),
                    "title": clause.title,
                    "text": clause.text,
                    "country": template.country,
                    "policy_type": template.policy_type,
                    "version": template.version,
                    "status": template.status.value
                })

            print(f"[DEBUG] texts prepared: {texts}")
            print(f"[DEBUG] metadata prepared: {metadata}")

            vectors: List[List[float]] = [_embed(t) for t in texts]

            print(f"[DEBUG] vectors computed: {vectors}")

            points: List[PointStruct] = [
                PointStruct(
                    id=str(uuid.uuid4()),  
                    vector=vectors[i],
                    payload=metadata[i]   
                )
                for i in range(len(vectors))
            ]

            print(f"[DEBUG] points to upsert: {points}")

            await TextDocumentProcessor.qdrant.upsert(
                collection_name=TextDocumentProcessor.collection_name,
                points=points
            )

            print("[DEBUG] Qdrant upsert successful")
            return ResponseSchema(success=True, message="Template embedded successfully", data={"clauses_count": len(points)})

        except Exception as e:
            print(f"[ERROR] Exception during embedding: {str(e)}")
            return ResponseSchema(success=False, message=f"Failed to embed template: {str(e)}", data=None)
    @staticmethod
    async def retrieve_policies(document_text: str, top_k: int = 5) -> ResponseSchema:
        """Search Qdrant for clauses similar to the input text."""
        if TextDocumentProcessor.qdrant is None or TextDocumentProcessor.embed_client is None:
            return ResponseSchema(success=False, message="Clients not initialized", data=None)

        try:
            query_vector: List[float] = _embed(document_text)

            results = await TextDocumentProcessor.qdrant.search(
                collection_name=TextDocumentProcessor.collection_name,
                query_vector=query_vector,
                limit=top_k
            )

            formatted: List[ClauseResponse] = [
                ClauseResponse(
                    clause_id=str(r.id),
                    template_id=str(r.payload.get("template_id", "")),
                    title=str(r.payload.get("title", "")),
                    text=str(r.payload.get("text", "")),
                    score=str(r.score),
                    country=str(r.payload.get("country", "")),
                    policy_type=str(r.payload.get("policy_type", "")),
                    version=str(r.payload.get("version", "")),
                )
                for r in results
            ]

            return ResponseSchema(success=True, message="Policies retrieved successfully", data=formatted)

        except Exception as e:
            return ResponseSchema(success=False, message=f"Failed to retrieve policies: {str(e)}", data=None)

    @staticmethod
    async def retrieve_clauses_by_template_ids(
        template_ids: List[str], document_text: str, top_k: int = 20
    ) -> ResponseSchema:
        """Search Qdrant for clauses similar to the input text, scoped to a specific set of templates."""
        if TextDocumentProcessor.qdrant is None or TextDocumentProcessor.embed_client is None:
            return ResponseSchema(success=False, message="Clients not initialized", data=None)

        if not template_ids:
            return ResponseSchema(success=True, message="No templates selected", data=[])

        try:
            query_vector: List[float] = _embed(document_text)

            results = await TextDocumentProcessor.qdrant.search(
                collection_name=TextDocumentProcessor.collection_name,
                query_vector=query_vector,
                query_filter=Filter(
                    must=[FieldCondition(key="template_id", match=MatchAny(any=template_ids))]
                ),
                limit=top_k,
            )

            formatted: List[ClauseResponse] = [
                ClauseResponse(
                    clause_id=str(r.payload.get("clause_id", r.id)),
                    template_id=str(r.payload.get("template_id", "")),
                    title=str(r.payload.get("title", "")),
                    text=str(r.payload.get("text", "")),
                    score=str(r.score),
                    country=str(r.payload.get("country", "")),
                    policy_type=str(r.payload.get("policy_type", "")),
                    version=str(r.payload.get("version", "")),
                )
                for r in results
            ]

            return ResponseSchema(success=True, message="Policies retrieved successfully", data=formatted)

        except Exception as e:
            return ResponseSchema(success=False, message=f"Failed to retrieve clauses: {str(e)}", data=None)

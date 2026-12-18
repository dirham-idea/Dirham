"""
Re-embed every policy into the bge-m3 collection (FR-LAW-01, #21) and, with
--drop-legacy, delete the old 768-dim `template_clauses_1` collection once
every policy is indexed. Safe to re-run: point ids are stable.

Needs the embedder up (Brev tunnel, or Ollama with bge-m3 for dense only).

Run with: uv run python scripts/reindex_policies.py [--drop-legacy]
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from beanie import init_beanie
from pymongo import AsyncMongoClient
from qdrant_client import AsyncQdrantClient

from app.config import settings
from app.models.policy import Template
from app.services.embedding import TextDocumentProcessor
from app.services.policy_reindex import reindex_all_policies


async def main(drop_legacy: bool) -> int:
    mongo = AsyncMongoClient(settings.MONGO_URI)
    await init_beanie(database=mongo[settings.MONGO_DB], document_models=[Template])
    qdrant = AsyncQdrantClient(url=settings.QDRANT_URL, port=6333)
    await TextDocumentProcessor.init(qdrant)

    report = await reindex_all_policies(qdrant, drop_legacy=drop_legacy)
    print(f"indexed {report.indexed} policies ({report.clauses} clauses) into {TextDocumentProcessor.collection_name}")
    if report.dense_only_clauses:
        print(f"WARNING: {report.dense_only_clauses} clauses have no sparse vector (Brev sparse server unreachable) — re-run once it is up")
    if report.failed:
        print(f"FAILED: {len(report.failed)} policies not indexed: {', '.join(report.failed)}")
        if drop_legacy:
            print("legacy collection kept because of the failures above")
        return 1
    if report.dropped_legacy:
        print("dropped the legacy collection template_clauses_1")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main("--drop-legacy" in sys.argv[1:])))

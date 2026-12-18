"""Re-embed every policy into the bge-m3 collection and retire the old
768-dim `template_clauses_1` one (FR-LAW-01). Run via `make policies-reindex`.

Idempotent: point ids are stable, so running it again replaces each
template's points. The legacy collection is dropped only when asked and only
after every policy was indexed, so a partial run never loses the old index.
"""
from dataclasses import dataclass, field
from typing import List

from qdrant_client import AsyncQdrantClient

from app.exceptions import HTTPBaseException
from app.logger import logger
from app.models.policy import PoStatus, Template
from app.repositories.policy import record_index_status
from app.services.embedding import LEGACY_COLLECTION, TextDocumentProcessor


@dataclass
class ReindexReport:
    indexed: int = 0
    clauses: int = 0
    dense_only_clauses: int = 0
    failed: List[str] = field(default_factory=list)
    dropped_legacy: bool = False


async def reindex_all_policies(qdrant: AsyncQdrantClient, drop_legacy: bool = False) -> ReindexReport:
    report = ReindexReport()
    async for template in Template.find(Template.status != PoStatus.DELETED):
        try:
            result = await TextDocumentProcessor.embed_template(template)
        except HTTPBaseException as e:
            logger.error("[reindex] template %s failed: %s", template.id, e.message)
            report.failed.append(str(template.id))
            await record_index_status(template, e.message)
            continue
        await record_index_status(template)
        report.indexed += 1
        report.clauses += result.data["clauses_count"]
        report.dense_only_clauses += result.data["dense_only"]

    if drop_legacy and not report.failed and LEGACY_COLLECTION != TextDocumentProcessor.collection_name:
        existing = await qdrant.get_collections()
        if LEGACY_COLLECTION in [c.name for c in existing.collections]:
            await qdrant.delete_collection(collection_name=LEGACY_COLLECTION)
            report.dropped_legacy = True
    return report

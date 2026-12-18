"""`make policies-reindex` (FR-LAW-01, #21): re-embeds every live policy and
drops the legacy 768-dim collection only after a fully successful run. The
embedder is stubbed at TextDocumentProcessor.embed_template."""
from types import SimpleNamespace

from app.exceptions import LLMUnavailable
from app.models.policy import Clause, PoStatus, Template
from app.services.embedding import LEGACY_COLLECTION, ResponseSchema, TextDocumentProcessor
from app.services.policy_reindex import reindex_all_policies


class FakeQdrant:
    def __init__(self, collections):
        self.collections = list(collections)
        self.deleted = []

    async def get_collections(self):
        return SimpleNamespace(collections=[SimpleNamespace(name=n) for n in self.collections])

    async def delete_collection(self, collection_name):
        self.deleted.append(collection_name)


async def _policy(name, status=PoStatus.ACTIVE, clauses=2):
    return await Template(
        name=name, country="Algeria", policy_type="Employment", status=status, created_by="a@b.c",
        clauses=[Clause(title=f"t{i}", text=f"x{i}") for i in range(clauses)],
    ).insert()


def _stub_embed(monkeypatch, fail_names=(), dense_only=0):
    seen = []

    async def embed(template):
        seen.append(template.name)
        if template.name in fail_names:
            raise LLMUnavailable("brev down")
        return ResponseSchema(success=True, message="ok", data={"clauses_count": len(template.clauses), "dense_only": dense_only})

    monkeypatch.setattr(TextDocumentProcessor, "embed_template", embed)
    monkeypatch.setattr(TextDocumentProcessor, "collection_name", "template_clauses_bge_m3")
    return seen


async def test_reindexes_live_policies_and_drops_legacy_when_asked(db, monkeypatch):
    await _policy("A")
    await _policy("B", status=PoStatus.DRAFT, clauses=1)
    await _policy("Gone", status=PoStatus.DELETED)
    seen = _stub_embed(monkeypatch, dense_only=1)
    qdrant = FakeQdrant([LEGACY_COLLECTION, "template_clauses_bge_m3"])

    report = await reindex_all_policies(qdrant, drop_legacy=True)

    assert sorted(seen) == ["A", "B"]
    assert (report.indexed, report.clauses, report.dense_only_clauses, report.failed) == (2, 3, 2, [])
    assert report.dropped_legacy is True and qdrant.deleted == [LEGACY_COLLECTION]


async def test_keeps_legacy_collection_without_the_flag(db, monkeypatch):
    await _policy("A")
    _stub_embed(monkeypatch)
    qdrant = FakeQdrant([LEGACY_COLLECTION])
    report = await reindex_all_policies(qdrant)
    assert report.dropped_legacy is False and qdrant.deleted == []


async def test_a_failure_is_reported_and_keeps_legacy_collection(db, monkeypatch):
    await _policy("A")
    down = await _policy("Down")
    _stub_embed(monkeypatch, fail_names={"Down"})
    qdrant = FakeQdrant([LEGACY_COLLECTION])

    report = await reindex_all_policies(qdrant, drop_legacy=True)

    assert report.indexed == 1 and report.failed == [str(down.id)]
    assert report.dropped_legacy is False and qdrant.deleted == []


async def test_missing_legacy_collection_is_not_an_error(db, monkeypatch):
    await _policy("A")
    _stub_embed(monkeypatch)
    report = await reindex_all_policies(FakeQdrant([]), drop_legacy=True)
    assert report.failed == [] and report.dropped_legacy is False

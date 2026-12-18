"""services/jo_corpus.py (#41): record preparation, the French-index join,
collection layout, resumable batched ingestion with retry, and grouped
search. Qdrant and the embedder are stubbed; record shapes are copied from
the real JORADP export."""
import json
from types import SimpleNamespace

import pytest

from app.config import settings
from app.exceptions import LLMTimeout, LLMUnavailable
from app.services import jo_corpus as jo
from app.services.embedding_client import SparseVector

INDEX_FR = {
    "id": "idx:fr:070146:jora:fr:2002:017", "kind": "index_entry", "edition": "fr", "text_id": "070146",
    "issue_id": "jora:fr:2002:017", "year": 2002, "issue_number": "17", "issue_date": "2002-03-06",
    "printed_page": 4, "title": "Relatif à la durée de travail du personnel navigant.", "text_type": "Décret exécutif",
    "number": "02-89", "signature_date": "2002-03-02", "authority": "MINISTERE DES TRANSPORTS",
    "heading": "Décret exécutif n° 02-89 du 02 Mars 2002",
    "relations": [
        {"kind": "amended_by", "label": "Modifié par", "text_id": "080001", "heading": None, "issue_id": "jora:fr:2008:010"},
        {"kind": "rectified_by", "label": "Rectificatif", "text_id": "070200", "heading": None, "issue_id": "jora:fr:2002:020"},
        {"kind": "something_else", "label": "?", "text_id": "1", "heading": None, "issue_id": None},
    ],
    "source_url": "https://www.joradp.dz/FTP/jo-francais/2002/F2002017.pdf",
    "text": "Décret exécutif n° 02-89 du 02 Mars 2002. Relatif à la durée de travail du personnel navigant.",
}
FULLTEXT_FR = {
    "id": "ft:fr:2002:017:p7:c3", "kind": "fulltext_chunk", "edition": "fr", "issue_id": "jora:fr:2002:017",
    "year": 2002, "issue_number": "17", "issue_date": "2002-03-06", "pdf_page": 7, "printed_page": 7,
    "chunk_index": 3, "is_sommaire": False, "text_id": "070146",
    "text_heading": "Décret exécutif n° 02-89 du 02 Mars 2002", "text_title": "Relatif à la durée de travail.",
    "text_type": "Décret exécutif", "text_id_basis": "continued_from_earlier_page", "texts_starting_on_page": [],
    "source_url": "https://www.joradp.dz/FTP/jo-francais/2002/F2002017.pdf#page=7",
    "text": "Art. 21. — La durée de l'astreinte à domicile ne peut excéder seize (16) heures.",
}
FULLTEXT_AR = {
    **FULLTEXT_FR, "id": "ft:ar:2018:022:p5:c0", "edition": "ar", "issue_id": "jora:ar:2018:022", "year": 2018,
    "text_type": None, "text_heading": "مرسوم تنفيذي رقم 02-89", "text_title": "يتعلق بمدة العمل",
    "source_url": "https://www.joradp.dz/FTP/jo-arabe/2018/A2018022.pdf#page=5",
    "text": "المادة 21 : لا يمكن أن تتجاوز مدة المداومة ست عشرة ساعة\n17 ىدامج ىلولأا ماع 1439",
}
INDEX_AR = {
    "id": "idx:ar:070146:jora:ar:2002:017", "kind": "index_entry", "edition": "ar", "text_id": "070146",
    "issue_id": "jora:ar:2002:017", "year": 2002, "issue_number": "17", "issue_date": "2002-03-06",
    "printed_page": 4, "title": "يتعلق بمدة العمل.", "heading": "مرسوم تنفيذي ممضي في 02 مارس 2002",
    "relations_raw": ["وزارة النقل"], "source_url": "https://www.joradp.dz/FTP/jo-arabe/2002/A2002017.pdf",
    "text": "مرسوم تنفيذي ممضي في 02 مارس 2002. يتعلق بمدة العمل",
}
SOMMAIRE = {**FULLTEXT_AR, "id": "ft:ar:2018:022:p3:c1", "is_sommaire": True, "text_id": None, "text_id_basis": "sommaire"}
COVER = {**FULLTEXT_FR, "id": "ft:fr:2002:017:p1:c0", "text_id": None, "text_id_basis": "unknown", "text": "JOURNAL OFFICIEL"}


@pytest.fixture
def meta():
    return {"070146": jo.meta_from_index_fr(INDEX_FR)}


# --- preparation -----------------------------------------------------------------

def test_point_id_is_stable_per_record():
    assert jo.point_id("a") == jo.point_id("a") != jo.point_id("b")


def test_index_fr_keeps_only_known_relation_kinds():
    m = jo.meta_from_index_fr(INDEX_FR)
    assert m.relations == (("amended_by", "080001", "jora:fr:2008:010"), ("rectified_by", "070200", "jora:fr:2002:020"))
    assert m.text_type == "Décret exécutif"


def test_fulltext_chunk_is_prefixed_with_its_law(meta):
    p = jo.prepare(FULLTEXT_FR, meta)
    assert p.embed_text == "Décret exécutif n° 02-89 du 02 Mars 2002 — Relatif à la durée de travail.\n" + FULLTEXT_FR["text"]
    assert p.payload["heading"] == FULLTEXT_FR["text_heading"]
    assert p.payload["amended"] is True and p.payload["repealed"] is False
    assert p.point_id == jo.point_id(FULLTEXT_FR["id"])


def test_chunk_without_text_id_is_embedded_bare(meta):
    p = jo.prepare(COVER, meta)
    assert p.embed_text == "JOURNAL OFFICIEL"
    assert p.payload["relations"] == []


def test_arabic_chunk_is_repaired_and_enriched_from_the_french_index(meta):
    p = jo.prepare(FULLTEXT_AR, meta)
    assert p.payload["text_type"] == "Décret exécutif"  # absent from Arabic records
    assert p.payload["text"] == FULLTEXT_AR["text"]  # the original is kept for quoting
    assert p.payload["text_repaired"].endswith("17 جمادى الأولى عام 1439")
    assert p.payload["ar_lines_repaired"] == 1 and p.repaired_lines == 1
    assert "جمادى الأولى" in p.embed_text
    assert [r["kind"] for r in p.payload["relations"]] == ["amended_by", "rectified_by"]


def test_arabic_index_gets_type_number_and_relations_from_french(meta):
    p = jo.prepare(INDEX_AR, meta)
    assert (p.payload["text_type"], p.payload["number"], p.payload["authority"]) == (
        "Décret exécutif", "02-89", "MINISTERE DES TRANSPORTS")
    assert p.payload["text_repaired"] is None and p.embed_text == INDEX_AR["text"]


def test_french_text_is_never_run_through_the_arabic_repair(meta):
    p = jo.prepare({**FULLTEXT_FR, "text": "ةرازو bizarre"}, meta)
    assert p.payload["text_repaired"] is None


@pytest.mark.parametrize("record", [SOMMAIRE, {**FULLTEXT_FR, "text": "   "}, {**FULLTEXT_FR, "text": None}])
def test_sommaire_and_empty_records_are_skipped(meta, record):
    assert jo.prepare(record, meta) is None


def test_unknown_text_id_still_indexes_without_enrichment():
    p = jo.prepare(FULLTEXT_AR, {})
    assert p.payload["text_type"] is None and p.payload["relations"] == []


def test_load_text_meta_streams_the_french_index(tmp_path):
    path = tmp_path / "index_fr.jsonl"
    path.write_text(json.dumps(INDEX_FR) + "\n\n" + json.dumps({**INDEX_FR, "text_id": None}) + "\n")
    assert list(jo.load_text_meta(path)) == ["070146"]


# --- collection ------------------------------------------------------------------

class FakeQdrant:
    def __init__(self, collections=(), fail_upserts=0):
        self.collections = list(collections)
        self.created = None
        self.indexes = []
        self.upserts = []
        self.fail_upserts = fail_upserts
        self.query = None
        self.points = []

    async def get_collections(self):
        return SimpleNamespace(collections=[SimpleNamespace(name=n) for n in self.collections])

    async def create_collection(self, **kwargs):
        self.created = kwargs

    async def create_payload_index(self, **kwargs):
        self.indexes.append((kwargs["field_name"], kwargs["field_schema"]))

    async def upsert(self, collection_name, points):
        if self.fail_upserts:
            self.fail_upserts -= 1
            raise ConnectionError("qdrant down")
        self.upserts.append(points)

    async def query_points(self, **kwargs):
        self.query = kwargs
        return SimpleNamespace(points=self.points)


async def test_collection_keeps_vectors_and_payload_on_disk_with_int8_in_ram():
    client = FakeQdrant()
    assert await jo.ensure_collection(client, "jo_test") == "jo_test"
    c = client.created
    assert c["vectors_config"]["dense"].size == settings.EMBED_DIM
    assert c["vectors_config"]["dense"].on_disk is True
    assert c["sparse_vectors_config"]["sparse"].index.on_disk is True
    assert c["quantization_config"].scalar.type == "int8" and c["quantization_config"].scalar.always_ram is True
    assert c["on_disk_payload"] is True
    assert {name for name, _ in client.indexes} == {"kind", "edition", "text_id", "text_type", "issue_id", "year", "repealed"}


async def test_existing_collection_is_left_alone():
    client = FakeQdrant(collections=["jo_test"])
    await jo.ensure_collection(client, "jo_test")
    assert client.created is None and client.indexes == []


# --- ingestion -------------------------------------------------------------------

@pytest.fixture
def embedder(monkeypatch):
    state = {"fail": [], "calls": 0, "sparse": True}

    async def dense(texts):
        state["calls"] += 1
        if state["fail"]:
            raise state["fail"].pop(0)
        return [[0.1, 0.2, 0.3] for _ in texts]

    async def sparse(texts):
        return [SparseVector(indices=[1], values=[0.5]) for _ in texts] if state["sparse"] else None

    monkeypatch.setattr(jo.embedding_client, "embed_dense", dense)
    monkeypatch.setattr(jo.embedding_client, "embed_sparse", sparse)
    return state


@pytest.fixture
def no_sleep(monkeypatch):
    slept = []

    async def fake_sleep(seconds):
        slept.append(seconds)

    original = jo.with_retry

    async def fast_retry(fn, attempts=4, base_delay=2.0, sleep=None):
        return await original(fn, attempts, base_delay, fake_sleep)

    monkeypatch.setattr(jo, "with_retry", fast_retry)
    return slept


def _write_file(tmp_path, records, name="fulltext_fr.jsonl"):
    path = tmp_path / name
    path.write_text("".join(json.dumps(r) + "\n" for r in records))
    return path


def _chunks(n):
    return [{**FULLTEXT_FR, "id": f"ft:fr:2002:017:p7:c{i}", "chunk_index": i} for i in range(n)]


async def test_ingest_batches_skips_sommaire_and_checkpoints(tmp_path, meta, embedder, no_sleep):
    path = _write_file(tmp_path, _chunks(5) + [SOMMAIRE] + _chunks(7)[5:])
    client, ckpt = FakeQdrant(), jo.Checkpoint(tmp_path / "ckpt.json")

    report = await jo.ingest_file(client, "jo_test", path, "fulltext_fr", meta, ckpt, batch_size=3)

    assert (report.read, report.skipped, report.written) == (8, 1, 7)
    assert [len(b) for b in client.upserts] == [3, 3, 1]
    assert client.upserts[0][0].vector["sparse"].indices == [1]
    assert client.upserts[0][0].payload["has_sparse"] is True
    assert json.loads((tmp_path / "ckpt.json").read_text()) == {"fulltext_fr": 8}


async def test_a_second_run_resumes_after_the_checkpoint(tmp_path, meta, embedder, no_sleep):
    path = _write_file(tmp_path, _chunks(6))
    ckpt_path = tmp_path / "ckpt.json"
    first = await jo.ingest_file(FakeQdrant(), "jo_test", path, "fulltext_fr", meta, jo.Checkpoint(ckpt_path), batch_size=2, limit=4)
    assert first.written == 4

    client = FakeQdrant()
    second = await jo.ingest_file(client, "jo_test", path, "fulltext_fr", meta, jo.Checkpoint(ckpt_path), batch_size=2)
    assert second.resumed_after_line == 4 and second.written == 2
    assert [p.payload["chunk_index"] for b in client.upserts for p in b] == [4, 5]


async def test_ollama_has_no_sparse_head_so_points_are_dense_only(tmp_path, meta, embedder, no_sleep):
    embedder["sparse"] = False
    client = FakeQdrant()
    await jo.ingest_file(client, "jo_test", _write_file(tmp_path, _chunks(1)), "fulltext_fr", meta, jo.Checkpoint(None))
    [[point]] = client.upserts
    assert set(point.vector) == {"dense"} and point.payload["has_sparse"] is False


async def test_embedder_outage_is_retried_with_backoff(tmp_path, meta, embedder, no_sleep):
    embedder["fail"] = [LLMUnavailable("down"), LLMTimeout("slow")]
    client = FakeQdrant()
    report = await jo.ingest_file(client, "jo_test", _write_file(tmp_path, _chunks(2)), "fulltext_fr", meta, jo.Checkpoint(None))
    assert report.written == 2 and no_sleep == [2.0, 4.0]


async def test_persistent_outage_raises_and_checkpoint_stays_at_last_written_batch(tmp_path, meta, embedder, no_sleep):
    path = _write_file(tmp_path, _chunks(4))
    ckpt = jo.Checkpoint(tmp_path / "ckpt.json")
    calls = {"n": 0}
    real_dense = jo.embedding_client.embed_dense

    async def dense_then_down(texts):
        calls["n"] += 1
        if calls["n"] > 1:
            raise LLMUnavailable("brev gone")
        return await real_dense(texts)

    jo.embedding_client.embed_dense = dense_then_down
    try:
        with pytest.raises(LLMUnavailable):
            await jo.ingest_file(FakeQdrant(), "jo_test", path, "fulltext_fr", meta, ckpt, batch_size=2)
    finally:
        jo.embedding_client.embed_dense = real_dense
    assert ckpt.line("fulltext_fr") == 2


async def test_qdrant_failure_is_typed(tmp_path, meta, embedder, no_sleep):
    with pytest.raises(LLMUnavailable):
        await jo.ingest_file(FakeQdrant(fail_upserts=1), "jo_test", _write_file(tmp_path, _chunks(1)), "fulltext_fr", meta, jo.Checkpoint(None))


# --- search ------------------------------------------------------------------------

def _point(score, text_id, record_id, relations=(), **extra):
    payload = {"id": record_id, "text_id": text_id, "kind": "fulltext_chunk", "edition": "fr", "year": 2002,
               "text_type": "Loi", "heading": "h", "title": "t", "source_url": "u", "text": "texte",
               "text_repaired": None, "relations": list(relations), **extra}
    return SimpleNamespace(score=score, payload=payload)


def test_group_hits_keeps_the_best_chunk_per_text_and_carries_warnings():
    points = [
        _point(0.7, "A", "a1"),
        _point(0.9, "A", "a2", relations=[{"kind": "repealed_by", "text_id": "Z", "issue_id": None}]),
        _point(0.8, "B", "b1", relations=[{"kind": "amended_by", "text_id": "Y", "issue_id": None}]),
        _point(0.6, None, "cover1"),
        _point(0.5, None, "cover2"),
    ]
    hits = jo.group_hits(points, limit=3)
    assert [(h.text_id, h.score) for h in hits] == [("A", 0.9), ("B", 0.8), (None, 0.6)]
    assert hits[0].repealed_by == ["Z"] and hits[1].amended_by == ["Y"]


def test_snippet_prefers_the_repaired_arabic_text():
    [hit] = jo.group_hits([_point(1.0, "A", "a", text="ىدامج", text_repaired="جمادى")], limit=1)
    assert hit.snippet == "جمادى"


def test_build_filter():
    assert jo.build_filter() is None
    f = jo.build_filter(edition="ar", kind="index_entry", year_from=2018, exclude_repealed=True)
    assert [c.key for c in f.must] == ["edition", "kind", "year"]
    assert f.must[2].range.gte == 2018 and f.must[2].range.lte is None
    assert f.must_not[0].key == "repealed"


async def test_search_is_hybrid_reranked_and_grouped(monkeypatch, embedder):
    from app.services.embedding_client import RerankResult

    seen = {}

    async def rerank(query, documents, top_n=None):
        seen["docs"] = documents
        # the amending law's chunk scored first by fusion; the reranker prefers the base law
        return [RerankResult(index=2, score=0.95), RerankResult(index=0, score=0.40), RerankResult(index=1, score=0.30)]

    monkeypatch.setattr(jo.embedding_client, "rerank", rerank)
    client = FakeQdrant()
    client.points = [_point(0.9, "AMEND", "m1"), _point(0.8, "AMEND", "m2"), _point(0.7, "BASE", "b1", text_repaired="جمادى")]
    hits = await jo.search_jo(client, "code civil", limit=5, collection="jo_test", edition="fr")
    assert client.query["query"].fusion == "rrf" and client.query["limit"] == 20
    for branch in client.query["prefetch"]:
        assert branch.filter.must[0].match.value == "fr"
    assert seen["docs"][2] == "h — t\nجمادى"  # reranker reads heading, title and the repaired text
    assert [(h.text_id, h.score) for h in hits] == [("BASE", 0.95), ("AMEND", 0.40)]


async def test_search_without_reranker_still_groups_by_fused_score(monkeypatch, embedder):
    async def no_rerank(query, documents, top_n=None):
        raise LLMUnavailable("ollama has no reranker")

    monkeypatch.setattr(jo.embedding_client, "rerank", no_rerank)
    client = FakeQdrant()
    client.points = [_point(0.9, "A", "a1"), _point(0.8, "A", "a2"), _point(0.7, "B", "b1")]
    hits = await jo.search_jo(client, "q", limit=5, collection="jo_test")
    assert [(h.text_id, h.score) for h in hits] == [("A", 0.9), ("B", 0.7)]

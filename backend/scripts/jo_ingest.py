"""
Load the Journal Officiel (JORADP) corpus into Qdrant (#41, FR-LAW-01/02).

Put the export's JSONL files (index_fr, index_ar, fulltext_fr, fulltext_ar)
in backend/data/jo/ (gitignored; /app/data/jo in the container). Files load
in the export README's order; a missing file is skipped with a warning.

Resumable: progress per file is kept in data/jo/.ingest-checkpoint.json, so
an interrupted run (Brev tunnel dropped, laptop slept) picks up after the
last written batch. Re-running from scratch is safe too: point ids are
uuid5(record id). Needs the embedder up (Brev tunnel; Ollama gives dense only).

Run with:
  uv run python scripts/jo_ingest.py [--dir data/jo] [--only fulltext_fr] [--limit N] [--batch 64] [--restart]
  uv run python scripts/jo_ingest.py --check     # run the test queries against what is loaded
"""
import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from qdrant_client import AsyncQdrantClient

from app.config import settings
from app.exceptions import HTTPBaseException
from app.services import jo_corpus as jo

# Queries the corpus must answer for the contract-review demo (issue #41).
CHECK_QUERIES = [
    ("Loi 90-11 relations de travail période d'essai", "fr"),
    ("protection des données à caractère personnel loi 18-07", "fr"),
    ("pratiques commerciales loi 04-02", "fr"),
    ("قانون علاقات العمل فترة التجربة", "ar"),
    ("حماية الأشخاص الطبيعيين في مجال معالجة المعطيات ذات الطابع الشخصي", "ar"),
]


async def ingest(args) -> int:
    data_dir = Path(args.dir)
    files = {key: data_dir / f"{key}.jsonl" for key in jo.FILE_ORDER}
    if not files["index_fr"].exists():
        print(f"missing {files['index_fr']}: the French index is needed to enrich every other file")
        return 1

    checkpoint_path = data_dir / ".ingest-checkpoint.json"
    if args.restart and checkpoint_path.exists():
        checkpoint_path.unlink()
    checkpoint = jo.Checkpoint(checkpoint_path)

    print("loading text metadata from index_fr …")
    text_meta = jo.load_text_meta(files["index_fr"])
    print(f"  {len(text_meta)} legal texts")

    qdrant = AsyncQdrantClient(url=settings.QDRANT_URL, port=6333)
    collection = await jo.ensure_collection(qdrant)
    keys = [args.only] if args.only else jo.FILE_ORDER
    for key in keys:
        if not files[key].exists():
            print(f"skip {key}: {files[key]} not found")
            continue
        print(f"{key}: ingesting (resuming after line {checkpoint.line(key)}) …")
        try:
            r = await jo.ingest_file(qdrant, collection, files[key], key, text_meta, checkpoint, args.batch, args.limit)
        except HTTPBaseException as e:
            print(f"FAILED {key}: {e.message} — re-run to resume from line {checkpoint.line(key)}")
            return 1
        print(f"  read {r.read}, skipped {r.skipped} (sommaire/empty), wrote {r.written}, repaired {r.repaired_lines} reversed Arabic lines")
    info = await qdrant.get_collection(collection)
    print(f"{collection}: {info.points_count} points")
    return 0


async def check() -> int:
    qdrant = AsyncQdrantClient(url=settings.QDRANT_URL, port=6333)
    for query, edition in CHECK_QUERIES:
        print(f"\n? {query}  [{edition}]")
        try:
            hits = await jo.search_jo(qdrant, query, limit=3, edition=edition)
        except HTTPBaseException as e:
            print(f"  FAILED: {e.message}")
            return 1
        if not hits:
            print("  no hits")
        for h in hits:
            warn = (" ⚠ repealed by " + ", ".join(h.repealed_by)) if h.repealed_by else (
                " (amended by " + ", ".join(h.amended_by[:3]) + ")" if h.amended_by else "")
            print(f"  {h.score:.3f} {h.year} {h.text_type or h.kind} — {h.heading}{warn}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dir", default="data/jo")
    parser.add_argument("--only", choices=jo.FILE_ORDER)
    parser.add_argument("--limit", type=int, help="write at most N points per file (sample run)")
    parser.add_argument("--batch", type=int, default=64)
    parser.add_argument("--restart", action="store_true", help="ignore the checkpoint")
    parser.add_argument("--check", action="store_true", help="only run the test queries")
    args = parser.parse_args()
    sys.exit(asyncio.run(check() if args.check else ingest(args)))

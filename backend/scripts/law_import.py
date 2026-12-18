"""
Import law source files into the law graph (Neo4j) and Qdrant
`law_articles_bge_m3` (#24, FR-LAW-04). Idempotent: re-running a file
updates it. Needs Neo4j and the embedder (Brev tunnel; Ollama = dense only).

Run with:
  uv run python scripts/law_import.py app/law_corpus/dz/loi-18-07.yaml [more.yaml ...]
  uv run python scripts/law_import.py --check app/law_corpus/dz/*.yaml   # validate only
"""
import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pydantic import ValidationError
from qdrant_client import AsyncQdrantClient

from app.config import settings
from app.exceptions import HTTPBaseException
from app.services.law_graph import LawGraph
from app.services.law_library import pending_amendments, import_law, load_law_file


async def main(paths, check_only: bool) -> int:
    laws = []
    for path in paths:
        try:
            laws.append(load_law_file(Path(path)))
        except (ValidationError, OSError) as e:
            print(f"INVALID {path}:\n{e}")
            return 1
    for law in laws:
        print(f"{law.law_id}: {len(law.articles)} articles, review {law.review.status}")
        # Say which amendments are not folded in: their articles are cited
        # as "original text", which may no longer be the law in force.
        pending = pending_amendments(law)
        if pending:
            print(f"  not up to date: amended by {', '.join(pending)}, not folded into the text")
        repealed = [a.label for a in law.articles if a.repealed_by]
        if repealed:
            print(f"  repealed articles kept out of force: {', '.join(repealed)}")
    if check_only:
        return 0
    try:
        graph = await LawGraph.driver()
        qdrant = AsyncQdrantClient(url=settings.QDRANT_URL, port=6333)
        for law in laws:
            r = await import_law(law, qdrant, graph)
            print(f"  imported {r.law_id}: {r.articles} articles, {r.points} vectors ({r.dense_only} dense-only), {r.references} references")
    except HTTPBaseException as e:
        print(f"FAILED: {e.message}")
        return 1
    finally:
        await LawGraph.close()
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="+")
    parser.add_argument("--check", action="store_true", help="validate the files only")
    args = parser.parse_args()
    sys.exit(asyncio.run(main(args.files, args.check)))

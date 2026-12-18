"""
Draft a law source file from the JORADP corpus export (#24, FR-LAW-04).

Reads index_fr.jsonl, fulltext_fr.jsonl and fulltext_ar.jsonl from --corpus
(default data/jo, as for `make jo-ingest`), splits the law's French and
Arabic text into articles and writes a YAML draft. The draft is NOT
reviewed: check every article against the JO PDF, fix what the report
lists, then set review.status/reviewed_by before committing it under
app/law_corpus/dz/.

Run with:
  uv run python scripts/law_build.py --text-id 098850 --expected-last 76 --out app/law_corpus/dz/loi-18-07.yaml
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import yaml

from app.services.law_library import LawSource
from app.services.law_source_builder import build_law_source
from app.services.law_splitter import split_report


class _LiteralDumper(yaml.SafeDumper):
    """Multi-line article text as `|` blocks, so a reviewer reads it as it
    is printed in the JO, and Arabic stays readable (allow_unicode)."""


def _str(dumper, value):
    style = "|" if "\n" in value else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


_LiteralDumper.add_representer(str, _str)


def _chunks(path: Path, text_id: str):
    needle = f'"{text_id}"'
    with path.open(encoding="utf-8") as f:
        for line in f:
            if needle in line:
                row = json.loads(line)
                if row.get("text_id") == text_id and not row.get("is_sommaire"):
                    yield row


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--text-id", required=True, help="SGG text id in the JORADP export, e.g. 098850 for Loi 18-07")
    p.add_argument("--corpus", default="data/jo")
    p.add_argument("--expected-last", type=int, help="number of the law's last article, to detect gaps")
    p.add_argument("--out", required=True)
    p.add_argument("--domain", required=True, help="law domain from app/law_corpus/domains.yaml: civil, labor, commercial, data")
    args = p.parse_args()

    corpus = Path(args.corpus)
    index = {}
    with (corpus / "index_fr.jsonl").open(encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            if row.get("text_id"):
                index[row["text_id"]] = row
    entry = index.get(args.text_id)
    if not entry:
        print(f"text_id {args.text_id} not in index_fr.jsonl")
        return 1

    fr = list(_chunks(corpus / "fulltext_fr.jsonl", args.text_id))
    ar = list(_chunks(corpus / "fulltext_ar.jsonl", args.text_id))
    source, report = build_law_source(entry, fr, ar, index, args.expected_last, domain=args.domain)
    LawSource.model_validate(source)  # the draft must at least be importable

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(yaml.dump(source, Dumper=_LiteralDumper, allow_unicode=True, sort_keys=False, width=1000), encoding="utf-8")
    print(f"{report.law_id}: {len(fr)} French and {len(ar)} Arabic chunks")
    print(split_report([r for r in (report.fr, report.ar) if r]))
    for lang, numbers in report.not_verbatim.items():
        if numbers:
            print(f"{lang}: NOT verbatim {numbers}")
    print(f"review.status: {report.status} -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

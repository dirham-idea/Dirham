"""Draft a law source file from the JORADP corpus export (#24).

Reads a law's full-text chunks (French and Arabic) and its French index
entry, splits both texts into articles (services/law_splitter.py) and fills
the metadata, relations and in-law references. Output is a *draft* for a
person to review against the JO PDF before it is committed: the review
status is never "reviewed" here, and the Arabic extraction defects the
splitter found are listed per article.
"""
import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple

from app.services.law_library import extract_refs
from app.services.law_splitter import SplitResult, split_articles, strip_headers, verbatim

# Text types in the JORADP index -> short, stable codes for law ids. Numbers
# restart per type (there is a Loi 18-07 and a Décret exécutif 18-07), so the
# type is part of the id.
KIND_CODES = {
    "Loi": ("loi", "LOI"),
    "Loi organique": ("loi_organique", "LO"),
    "Ordonnance": ("ordonnance", "ORD"),
    "Décret législatif": ("decret_legislatif", "DL"),
    "Décret présidentiel": ("decret_presidentiel", "DP"),
    "Décret exécutif": ("decret_executif", "DE"),
    "Décret": ("decret", "D"),
    "Arrêté": ("arrete", "ARR"),
    "Arrêté interministériel": ("arrete_interministeriel", "AI"),
}


def law_id_for(text_type: Optional[str], number: Optional[str], text_id: Optional[str]) -> str:
    _, code = KIND_CODES.get(text_type or "", ("autre", "TXT"))
    if number:
        return f"DZ-{code}-{number}"
    return f"DZ-SGG-{text_id}"  # texts without a number (some arrêtés)


def ordered_text(chunks: Iterable[dict]) -> Tuple[str, List[Tuple[int, str]]]:
    """The law's text in page order, and (pdf_page, text) per chunk."""
    rows = sorted(chunks, key=lambda r: (r["pdf_page"], r["chunk_index"]))
    return "\n".join(r["text"] for r in rows), [(r["pdf_page"], r["text"]) for r in rows]


def page_of(article_text: str, pages: List[Tuple[int, str]], lang: str) -> Optional[int]:
    """The PDF page where an article starts: the first chunk containing its
    opening words."""
    probe = re.sub(r"\s+", "", article_text)[:40]
    for page, text in pages:
        if probe and probe in re.sub(r"\s+", "", strip_headers(text, lang)):
            return page
    return None


@dataclass
class BuildReport:
    law_id: str
    fr: Optional[SplitResult]
    ar: Optional[SplitResult]
    not_verbatim: Dict[str, List[int]]
    status: str


def build_law_source(
    index_entry: dict,
    fr_chunks: List[dict],
    ar_chunks: List[dict],
    related_index: Dict[str, dict],
    expected_last: Optional[int] = None,
    domain: str = "civil",
) -> Tuple[Dict[str, Any], BuildReport]:
    """(source file dict, report). `related_index` maps text_id -> index entry
    for the texts this one's relations point at."""
    law_id = law_id_for(index_entry.get("text_type"), index_entry.get("number"), index_entry.get("text_id"))
    kind, _ = KIND_CODES.get(index_entry.get("text_type") or "", ("autre", "TXT"))

    splits: Dict[str, Optional[SplitResult]] = {"fr": None, "ar": None}
    pages: Dict[str, List[Tuple[int, str]]] = {}
    not_verbatim: Dict[str, List[int]] = {}
    for lang, chunks in (("fr", fr_chunks), ("ar", ar_chunks)):
        if not chunks:
            continue
        text, pages[lang] = ordered_text(chunks)
        result = split_articles(text, lang, expected_last)
        splits[lang] = result
        source = strip_headers(text, lang)
        not_verbatim[lang] = [a.number for a in result.articles if not verbatim(a.text, source)]

    numbers = sorted({a.number for r in splits.values() if r for a in r.articles})
    by_lang = {lang: {a.number: a.text for a in r.articles} for lang, r in splits.items() if r}
    articles = []
    for n in numbers:
        entry: Dict[str, Any] = {"number": n}
        refs = set()
        for lang in ("fr", "ar"):
            text = by_lang.get(lang, {}).get(n)
            if text:
                entry[f"text_{lang}"] = text
                entry[f"page_{lang}"] = page_of(text, pages[lang], lang)
                refs |= set(extract_refs(text, lang, n))
        entry["refers_to"] = sorted(r for r in refs if r in numbers)
        if splits["ar"] and n in splits["ar"].suspect:
            entry["needs_review_ar"] = splits["ar"].suspect[n]
        articles.append(entry)

    relations = []
    for rel in index_entry.get("relations") or []:
        other = related_index.get(rel.get("text_id") or "")
        if rel.get("kind") not in ("amended_by", "repealed_by", "rectified_by", "implemented_by") or not other:
            continue
        relations.append({
            "kind": rel["kind"],
            "law_id": law_id_for(other.get("text_type"), other.get("number"), other.get("text_id")),
            "title": other.get("heading"),
            "date": other.get("signature_date"),
        })

    complete = all(r.complete for r in splits.values() if r) and any(splits.values())
    clean = complete and not any(not_verbatim.values()) and not (splits["ar"] and splits["ar"].suspect)
    status = "machine_verified" if clean else "draft"
    problems = []
    for lang, r in splits.items():
        if r and not r.complete:
            problems.append(f"{lang}: missing {r.missing}, duplicates {r.duplicates}")
        if not_verbatim.get(lang):
            problems.append(f"{lang}: not verbatim {not_verbatim[lang]}")
    if splits["ar"] and splits["ar"].suspect:
        problems.append(f"ar: {len(splits['ar'].suspect)} articles with extraction defects (needs_review_ar)")

    ar_url = next((c["source_url"].split("#")[0] for c in ar_chunks), None)
    ar_title = next((c.get("text_title") for c in ar_chunks if c.get("text_title")), None)
    source = {
        "law_id": law_id,
        "jurisdiction": "DZ",
        "domain": domain,
        "kind": kind,
        "number": index_entry.get("number"),
        "title_fr": index_entry.get("title"),
        "title_ar": ar_title,
        "signature_date": index_entry.get("signature_date"),
        "jo_ref": f"JO n°{index_entry.get('issue_number')} du {index_entry.get('issue_date')}",
        "source_url_fr": (index_entry.get("source_url") or "").split("#")[0] or None,
        "source_url_ar": ar_url,
        "corpus_text_id": index_entry.get("text_id"),
        "consolidated": not any(r["kind"] == "amended_by" for r in relations),
        "relations": relations,
        "review": {
            "status": status,
            "reviewed_by": None,
            "notes": "Split by machine from the JORADP extraction; check every article against the JO PDF before marking reviewed."
            + (" Problems: " + "; ".join(problems) if problems else ""),
        },
        "articles": articles,
    }
    return source, BuildReport(law_id=law_id, fr=splits["fr"], ar=splits["ar"], not_verbatim=not_verbatim, status=status)

"""services/law_source_builder.py (#24): a JORADP corpus law becomes a
draft source file. Chunk and index shapes are the real export's."""
from app.services.law_library import LawSource
from app.services.law_source_builder import build_law_source, law_id_for

INDEX = {
    "text_id": "098850", "text_type": "Loi", "number": "18-07", "signature_date": "2018-06-10",
    "issue_number": "34", "issue_date": "2018-06-10", "heading": "Loi n° 18-07 du 10 Juin 2018",
    "title": "Relative à la protection des personnes physiques.",
    "source_url": "https://www.joradp.dz/FTP/jo-francais/2018/F2018034.pdf",
    "relations": [
        {"kind": "amended_by", "text_id": "200001"},
        {"kind": "implemented_by", "text_id": "200002"},
        {"kind": "amended_by", "text_id": "999999"},  # not in the index: skipped
    ],
}
RELATED = {
    "200001": {"text_id": "200001", "text_type": "Loi", "number": "25-11", "heading": "Loi n° 25-11", "signature_date": "2025-07-24"},
    "200002": {"text_id": "200002", "text_type": "Décret présidentiel", "number": "22-187", "heading": "DP 22-187", "signature_date": "2022-05-18"},
}


def _chunk(page, idx, text, lang="fr", title=None):
    base = "https://www.joradp.dz/FTP/jo-arabe/2018/A2018034.pdf" if lang == "ar" else INDEX["source_url"]
    return {"pdf_page": page, "chunk_index": idx, "text": text, "source_url": f"{base}#page={page}", "text_title": title}


FR = [
    _chunk(11, 0, "Art. 1er. — La présente loi a pour objet de fixer les règles."),
    _chunk(10, 0, "Loi n° 18-07 … Promulgue la loi dont la teneur suit :"),  # out of order on purpose
    _chunk(11, 1, "Art. 2. — Conformément à l'article 1er … Art. 3. — Voir l'article 2 de la présente loi."),
]
AR = [
    _chunk(12, 0, "المادة الأولى : يهدف هذا القانون إلى تحديد قواعد الحماية.", "ar", "يتعلق بحماية الأشخاص"),
    _chunk(12, 1, "المادة 2 : وبغرامة من 000.100 دج.\nالمادة 3 : طبقا للمادة 2 من هذا القانون.", "ar"),
]


def test_law_ids_carry_the_text_type():
    assert law_id_for("Loi", "18-07", "1") == "DZ-LOI-18-07"
    assert law_id_for("Décret exécutif", "18-07", "1") == "DZ-DE-18-07"
    assert law_id_for("Arrêté", None, "123456") == "DZ-SGG-123456"


def test_builds_a_valid_draft_with_metadata_relations_pages_and_refs():
    source, report = build_law_source(INDEX, FR, AR, RELATED, expected_last=3)
    law = LawSource.model_validate(source)
    assert (law.law_id, law.kind, law.number, law.jo_ref) == ("DZ-LOI-18-07", "loi", "18-07", "JO n°34 du 2018-06-10")
    assert law.title_ar == "يتعلق بحماية الأشخاص"
    assert law.source_url_ar == "https://www.joradp.dz/FTP/jo-arabe/2018/A2018034.pdf"
    assert [(r.kind, r.law_id) for r in law.relations] == [("amended_by", "DZ-LOI-25-11"), ("implemented_by", "DZ-DP-22-187")]
    assert law.consolidated is False  # an amendment exists and is not folded in
    art = {a.number: a for a in law.articles}
    assert art[1].page_fr == 11 and art[1].page_ar == 12
    assert art[3].refers_to == [2]
    assert art[2].needs_review_ar == ["reversed number groups"]
    # the Arabic defect keeps the whole law a draft, and says why
    assert law.review.status == "draft" and law.review.reviewed_by is None
    assert "extraction defects" in law.review.notes
    assert report.not_verbatim == {"fr": [], "ar": []}


def test_clean_complete_split_is_machine_verified_never_reviewed():
    clean_ar = [_chunk(12, 0, "المادة الأولى : نص.\nالمادة 2 : نص.\nالمادة 3 : نص.", "ar")]
    source, report = build_law_source({**INDEX, "relations": []}, FR, clean_ar, RELATED, expected_last=3)
    assert report.status == "machine_verified" and source["review"]["status"] == "machine_verified"
    assert source["consolidated"] is True


def test_gaps_keep_it_a_draft():
    source, _ = build_law_source(INDEX, FR, [], RELATED, expected_last=5)
    assert source["review"]["status"] == "draft" and "missing [4, 5]" in source["review"]["notes"]

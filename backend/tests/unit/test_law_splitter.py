"""services/law_splitter.py (#24): cut official JO text into articles,
verbatim. Fragments are from Loi 18-07 as extracted from JO 2018 n°34."""
import pytest

from app.services.law_splitter import ar_suspects, split_articles, split_report, strip_headers, verbatim

FR = (
    "Loi n° 18-07 du 25 Ramadhan 1439 correspondant au 10 juin 2018 relative à la protection des personnes "
    "physiques. Vu la Constitution, notamment ses articles 46, 136 ; Promulgue la loi dont la teneur suit : "
    "TITRE I DISPOSITIONS GENERALES Art. 1er. — La présente loi a pour objet de fixer les règles de protection "
    "des personnes physiques dans le traitement des données à caractère personnel. Art. 2. — Le traitement des "
    "données à caractère personnel, quelle qu'en soit l'origine, doit se faire dans le respect de la dignité "
    "humaine, conformément à l'article 43 de la présente loi.\n"
    "JOURNAL OFFICIEL DE LA REPUBLIQUE ALGERIENNE N° 34\n"
    "Art. 3. — Au sens de la présente loi, on entend par :"
)

AR = (
    "– وبعد مصادقة البرلمان،\nيصدر القانون الآتي نصه :\nالباب الأول\nأحكام عامة\n"
    "المادّة الأولى : يهدف هذا القانون إلى تحديد قواعد\nحماية الأشخاص الطبيعيين.\n"
    "ية للجمهوريّة الجزائريّة / العدد 34 الجريدة الرسم  المادّة 2 : يجب أن تتم معالجة المعطيات\n"
    "طبقا للمادة 43 من هذا القانون.\n"
    "المادة 3 : يقصد في مفهوم هذا القانون بما يأتي :"
)


def test_french_markers_mid_line_with_1er_and_headers_dropped():
    r = split_articles(FR, "fr")
    assert [a.number for a in r.articles] == [1, 2, 3]
    assert r.articles[0].text.startswith("La présente loi a pour objet")
    # a lower-case cross-reference is not a marker, and the page header is gone
    assert "conformément à l'article 43 de la présente loi." in r.articles[1].text
    assert "JOURNAL OFFICIEL" not in r.articles[1].text
    assert r.preamble.startswith("Loi n° 18-07") and r.preamble.endswith("DISPOSITIONS GENERALES")
    assert r.complete


def test_arabic_markers_with_shadda_ordinal_and_glued_header():
    r = split_articles(AR, "ar")
    assert [a.number for a in r.articles] == [1, 2, 3]
    assert r.articles[0].text == "يهدف هذا القانون إلى تحديد قواعد\nحماية الأشخاص الطبيعيين."
    # `المادة 43` inside a sentence (no colon) is a reference, not article 43
    assert r.articles[1].text.endswith("طبقا للمادة 43 من هذا القانون.")
    assert "الجريدة" not in r.articles[1].text
    assert r.complete


def test_out_of_order_columns_are_resorted():
    text = "Art. 1er. — un. Art. 3. — trois. Art. 2. — deux."
    assert [(a.number, a.text) for a in split_articles(text, "fr").articles] == [(1, "un."), (2, "deux."), (3, "trois.")]


def test_gaps_duplicates_and_expected_last_are_reported():
    r = split_articles("Art. 1er. — a. Art. 3. — c. Art. 3. — c bis.", "fr", expected_last=5)
    assert r.missing == [2, 4, 5] and r.duplicates == [3]
    assert not r.complete
    assert "NEEDS REVIEW" in split_report([r]) and "missing [2, 4, 5]" in split_report([r])


def test_text_without_markers_is_all_preamble():
    r = split_articles("Décret exécutif portant nomination.", "fr")
    assert r.articles == [] and not r.complete and r.preamble


def test_unsupported_language_is_refused():
    with pytest.raises(ValueError):
        split_articles("x", "en")


def test_every_split_article_is_verbatim_from_the_source():
    for text, lang in ((FR, "fr"), (AR, "ar")):
        source = strip_headers(text, lang)
        assert all(verbatim(a.text, source) for a in split_articles(text, lang).articles)
    assert not verbatim("un texte inventé", FR)


@pytest.mark.parametrize(
    "text, label",
    [
        ("وبغرامة من 000.100 دج إلى 000.300 دج", "reversed number groups"),
        ("الطابع الشخصي إ ّ\nلا بالموافقة الصريحة", "broken word (spaced shadda)"),
        ("ذات\nلا بالموافقة الصريحة للشخص المعني", "line starts mid-word"),
    ],
)
def test_arabic_extraction_defects_are_flagged(text, label):
    assert label in ar_suspects(text)


def test_clean_arabic_is_not_flagged():
    assert ar_suspects("يهدف هذا القانون إلى تحديد قواعد حماية الأشخاص، وبغرامة من 100.000 دج") == []
    r = split_articles("المادة الأولى : نص سليم.\nالمادة 2 : وبغرامة من 000.100 دج.", "ar")
    assert r.suspect == {2: ["reversed number groups"]}

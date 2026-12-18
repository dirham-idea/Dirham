"""services/arabic_text.py (#41): reversed-Arabic repair. Every case below
is a real string from the JORADP Arabic full-text export."""
import pytest

from app.services.arabic_text import is_reversed_line, repair_reversed_arabic, unreverse_word


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("ىدامج", "جمادى"),
        ("رياربف", "فبراير"),
        ("ةنيطنسق", "قسنطينة"),
        ("ةرازو", "وزارة"),
        ("لماع", "عامل"),  # final lam-meem is not a ligature: plain reversal
        # article + ligature cluster at the raw end
        ("ىلولأا", "الأولى"),
        ("ةيئادتبلاا", "الابتدائية"),
        ("تادامتعلاا", "الاعتمادات"),
        ("ةفللجا", "الجلفة"),
        ("ةروطتلما", "المتطورة"),
        ("ةصصلمخا", "المخصصة"),
        # plain article at the raw end, lam-alef ligature mid-word
        ("بابشلا", "الشباب"),
        ("ةيراجتلا", "التجارية"),
        ("ةيبرعلا", "العربية"),
        ("تاقلاعلا", "العلاقات"),
        # lam-alef at the raw start is a reversed word-final alef-lam
        ("لاغشلأل", "للأشغال"),
        # article carrying a prefix letter (و "and", ب "with")
        ("ةضايرلاو", "والرياضة"),
        ("ةروطتلماو", "والمتطورة"),
        ("ةيراجتلاب", "بالتجارية"),
    ],
)
def test_unreverse_word(raw, expected):
    assert unreverse_word(raw) == expected


def test_repairs_a_reversed_date_line_and_keeps_numbers():
    text, fixed = repair_reversed_arabic("17 ىدامج ىلولأا ماع 1439 ه 4 رياربف ةنس 2018 م")
    assert text == "17 جمادى الأولى عام 1439 ه 4 فبراير سنة 2018 م"
    assert fixed == 1


@pytest.mark.parametrize(
    "line",
    [
        "المادة 18 : تحدد فترة التجربة بستة أشهر",
        "يتضمن تعيين أعضاء مجلس إدارة الوكالة الوطنية",
        # words that legitimately end in لا (شمالا) must not trigger it
        "0,42'' 8' 0° شرقا، ع = 24,97'' 49' 34° شمالا",
        "Art. 20. — La durée de l'astreinte à domicile ne peut excéder seize heures.",
        "1090,00 د.ج",
        "",
    ],
)
def test_correct_lines_are_left_alone(line):
    assert not is_reversed_line(line)
    assert repair_reversed_arabic(line) == (line, 0)


def test_only_reversed_lines_of_a_chunk_change():
    chunk = "المادة 5 : يحدد هذا المرسوم\nةرازو بابشلا ةضايرلاو\nحرّر بالجزائر في 4 يناير"
    text, fixed = repair_reversed_arabic(chunk)
    first, second, third = text.split("\n")
    assert first == "المادة 5 : يحدد هذا المرسوم"
    assert second == "وزارة الشباب والرياضة"
    assert third == "حرّر بالجزائر في 4 يناير"
    assert fixed == 1

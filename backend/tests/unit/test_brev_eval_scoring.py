"""The live eval's scoring rules (scripts/brev_eval.py). No model is called —
only the deterministic comparison of results against expected.json."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from brev_eval import normalize_clause_id, normalize_text, score_compliance, score_extraction  # noqa: E402

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "brev_eval"
EXPECTED = json.loads((FIXTURES / "expected.json").read_text(encoding="utf-8"))
EN, AR = EXPECTED["contracts"]


def _perfect_clauses(spec):
    clauses = [{"clause_id": cid, "text": text + "."} for cid, text in spec["clauses"].items()]
    clauses += [{"clause_id": f"3.2({chr(97 + i)})", "text": t} for i, t in enumerate(spec["text_only"])]
    return clauses


def test_normalize_clause_id_handles_arabic_digits_and_decoration():
    assert normalize_clause_id("٥") == "5"
    assert normalize_clause_id("١٠") == "10"
    assert normalize_clause_id("4.2.") == "4.2"
    assert normalize_clause_id("(a)") == "a"
    assert normalize_clause_id("Clause 9.2") == "9.2"


def test_normalize_text_ignores_trimmed_punctuation_and_whitespace():
    assert normalize_text("  Supplier shall:\n") == "Supplier shall"
    # Curly quotes are unified; edge quotes are trimmed on both sides of a
    # comparison, so an inner quote is what survives.
    assert normalize_text("the “Fees” means") == 'the "Fees" means'


def test_every_fixture_clause_is_verbatim_in_its_source():
    # Guards the fixtures themselves: a typo in expected.json would make the
    # live eval fail for a reason that has nothing to do with the model.
    for spec in EXPECTED["contracts"]:
        source = normalize_text((FIXTURES / spec["file"]).read_text(encoding="utf-8"))
        for cid, text in spec["clauses"].items():
            assert normalize_text(text) in source, (spec["file"], cid)
        for fragment in spec["text_only"]:
            assert normalize_text(fragment) in source, (spec["file"], fragment)


def test_perfect_extraction_passes():
    source = (FIXTURES / EN["file"]).read_text(encoding="utf-8")
    result = score_extraction(EN, _perfect_clauses(EN), source)
    assert result["passed"], result
    assert result["clauses_ok"] == len(EN["clauses"])


def test_arabic_ids_in_arabic_indic_digits_still_match():
    source = (FIXTURES / AR["file"]).read_text(encoding="utf-8")
    to_arabic = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
    clauses = [{"clause_id": cid.translate(to_arabic), "text": text} for cid, text in AR["clauses"].items()]
    assert score_extraction(AR, clauses, source)["passed"]


def test_missing_paraphrased_and_invented_clauses_fail():
    source = (FIXTURES / EN["file"]).read_text(encoding="utf-8")
    clauses = [c for c in _perfect_clauses(EN) if c["clause_id"] != "8.1"]
    clauses = [{**c, "text": "Customer pays within 90 days"} if c["clause_id"] == "4.2" else c for c in clauses]
    clauses.append({"clause_id": "12.1", "text": "Supplier may subcontract freely."})

    result = score_extraction(EN, clauses, source)
    assert not result["passed"]
    assert result["missing_ids"] == ["8.1"]
    assert result["not_verbatim"] == ["4.2"]
    assert "12.1" in result["invented_clauses"]


def _finding(clause_id, policy):
    return {"affected_clauses": [{"clause_id": clause_id}], "policy_violations": [{"policy_name": policy}]}


def test_all_planted_violations_found_passes():
    names = [p["name"] for p in EXPECTED["policies"]]
    findings = [_finding(v["clause_id"], v["policy"]) for v in EN["violations"]]
    findings.append({"affected_clauses": [{"clause_id": "10.1"}], "policy_violations": []})  # extra, legit
    result = score_compliance(EN["violations"], findings, list(EN["clauses"]), names)
    assert result["passed"], result


def test_missed_violation_or_invented_references_fail():
    names = [p["name"] for p in EXPECTED["policies"]]
    findings = [
        _finding("4.2", "Payment Terms Policy"),
        _finding("8.1", "Some Other Policy"),       # right clause, wrong policy -> missed + invented name
        _finding("99.9", "Confidentiality Policy"),  # invented clause id; 9.2 missed
    ]
    result = score_compliance(EN["violations"], findings, list(EN["clauses"]), names)
    assert not result["passed"]
    assert {v["clause_id"] for v in result["missed"]} == {"8.1", "9.2"}
    assert result["invented_clause_ids"] == ["99.9"]
    assert result["invented_policy_names"] == ["some other policy"]


def test_arabic_violation_matches_arabic_indic_clause_id():
    names = [p["name"] for p in EXPECTED["policies"]]
    result = score_compliance(AR["violations"], [_finding("٥", "payment terms policy")], ["٥"], names)
    assert result["passed"], result


def test_arabic_diacritics_do_not_count_as_a_transcription_error():
    # Observed live on Qwen3.8: tanween dropped (وفقاً -> وفقا), words intact.
    assert normalize_text("وفقاً للملحق") == normalize_text("وفقا للملحق")
    assert normalize_text("يوماً") == "يوما"
    assert normalize_text("شهراً") != normalize_text("شهرين")  # a real change still differs

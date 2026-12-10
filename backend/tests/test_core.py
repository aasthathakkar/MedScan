from datetime import date

import pytest

from medscan_core import expiry, label, safety
from medscan_core.knowledge import get_kb

REF = date(2026, 12, 7)


@pytest.mark.parametrize("name,generic", [
    ("Dolo 650", "paracetamol"),
    ("Crocin Advance", "paracetamol"),
    ("Ecosprin 75", "aspirin"),
    ("Pan-40", "pantoprazole"),
    ("Combiflam", "ibuprofen"),
    ("vitamin c 500mg", "vitamin c"),
    ("ACETAMINOPHEN", "paracetamol"),
])
def test_resolves_brands_and_aliases(name, generic):
    assert get_kb().resolve(name).medicine.name == generic


@pytest.mark.parametrize("name", ["pa", "a", "", "sertraline", "tab"])
def test_does_not_guess_from_fragments(name):
    assert get_kb().resolve(name) is None


def test_interaction_found_through_brand_name():
    r = safety.check("ibuprofen", age=30, other_medicines=["Ecosprin"])
    assert r["safe"] is False
    assert r["interaction_details"][0]["resolved_as"] == "aspirin"


def test_duplicate_ingredient_flagged():
    r = safety.check("Crocin", other_medicines=["Dolo 650"])
    assert r["safe"] is False
    assert r["duplicate_ingredients"] == ["Dolo 650"]


def test_drug_class_interaction():
    r = safety.check("ibuprofen", other_medicines=["Amlong"])
    assert r["safe"] is False


def test_age_limit():
    r = safety.check("aspirin", age=12)
    assert r["safe"] is False and r["warnings"][0].startswith("Not recommended under age 16")


def test_unknown_medicine_is_not_safe():
    r = safety.check("xyzzy")
    assert r["recognized"] is False and r["safe"] is None


def test_single_letter_other_medicine_does_not_match_everything():
    assert safety.check("cetirizine", other_medicines=["a"])["interactions"] == []


def test_unrecognized_other_medicine_is_reported():
    r = safety.check("paracetamol", other_medicines=["sertraline"])
    assert r["unrecognized_other_medicines"] == ["sertraline"]
    assert "sertraline" in r["warnings"][-1]


@pytest.mark.parametrize("text,exp,status", [
    ("MFG. JAN 2024 EXP. DEC 2026", "12/2026", "expiring_soon"),   # MFG printed first
    ("Mfd: 03/2025\nExp: 02/2028", "02/2028", "valid"),
    ("B.No AB12 MFG 01/24 EXP 12/25", "12/2025", "expired"),
    ("M.R.P. Rs 10.25 incl taxes\nEXP 01/2028", "01/2028", "valid"),  # price ignored
    ("EXP 31.12.26", "12/2026", "expiring_soon"),
    ("Use before 2027-03", "03/2027", "valid"),
    ("EXP.\nFEB.28", "02/2028", "valid"),                            # OCR split lines
    ("Paracetamol 650mg 7022", None, "unknown"),                     # implausible year
    ("Mfg 05/2026", None, "unknown"),                                # only a MFG date
])
def test_expiry_parsing(text, exp, status):
    r = expiry.parse_expiry(text, REF)
    assert (r["expiry"], r["expiry_status"]) == (exp, status)


def test_label_prefers_printed_ingredient():
    r = label.analyze_label_text("DOLO 650\nParacetamol Tablets IP 650 mg\nMFG 01/2025 EXP 12/2027", REF)
    assert r["matched_ingredient"] == "paracetamol"
    assert r["match_method"] == "ingredient_name"
    assert r["expiry"] == "12/2027" and r["manufactured"] == "01/2025"


def test_label_brand_only():
    r = label.analyze_label_text("CALPOL 500", REF)
    assert (r["matched_ingredient"], r["match_method"]) == ("paracetamol", "brand_name")


def test_symptom_medicines_all_exist_in_knowledge_base():
    from medscan_core.symptom_data import CONDITION_MEDICINES, PHRASES
    kb = get_kb()
    for cond, meds in CONDITION_MEDICINES.items():
        assert cond in PHRASES, cond
        for m in meds:
            assert kb.get(m) is not None, (cond, m)


@pytest.mark.parametrize("text,condition", [
    ("loose motions since morning", "diarrhea"),
    ("sir dard aur bukhar", "headache"),
    ("burning in chest after food", "acidity"),
    ("sneezing and runny nose", "allergy"),
])
def test_symptom_model_finds_condition(text, condition):
    from medscan_core import symptoms
    conds = [c["condition"] for c in symptoms.get_model().analyze(text)["conditions"]]
    assert condition in conds[:2]


@pytest.mark.parametrize("text", ["depression", "chest pain on left side", "want to lose weight", "urine infection"])
def test_symptom_model_abstains_out_of_scope(text):
    from medscan_core import symptoms
    assert symptoms.suggest(text) == []


def test_symptom_model_quality_does_not_regress():
    """Guard on the held-out half of eval/symptom_queries.csv."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))
    from evaluate_symptoms import load_queries, score
    from medscan_core import symptoms
    q = load_queries()
    r = score(q[q.split == "test"], lambda t: [m["medicine"] for m in symptoms.get_model().analyze(t)["matches"]])
    assert r["overall"] >= 0.90, r["misses"]


def _png_bytes():
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (3000, 1000), "white").save(buf, format="PNG")
    return buf.getvalue()


def test_scan_image_with_fake_ocr(monkeypatch):
    """The OCR pipeline (validate, downscale, read, resolve) without PyTorch."""
    from medscan_core import ocr

    class FakeReader:
        def readtext(self, path):
            from PIL import Image
            assert max(Image.open(path).size) <= ocr.MAX_SIDE_PX
            return [([[0, 0], [9, 0], [9, 40], [0, 40]], "ZEROPAIN", 0.9),
                    ([[0, 50], [9, 50], [9, 60], [0, 60]], "Mfg 01/2025 Exp 12/2027", 0.9)]

    monkeypatch.setattr(ocr, "_get_reader", lambda: FakeReader())
    r = ocr.scan_image(_png_bytes(), REF)
    # Unknown brand: falls back to the tallest text block, unverified.
    assert (r["medicine_name"], r["match_method"], r["recognized"]) == ("ZEROPAIN", "ocr_fallback", False)
    assert r["expiry"] == "12/2027"


def test_scan_rejects_non_images():
    from medscan_core import ocr
    with pytest.raises(ocr.ImageError):
        ocr.scan_image(b"definitely not an image")


# --- data fixes (sources in medscan_core/data_combinations.py and data_ingredients.py)

@pytest.mark.parametrize("brand,other", [("Combiflam", "Dolo 650"), ("Sinarest", "Crocin"),
                                         ("D-Cold Total", "Calpol"), ("Ibugesic Plus", "paracetamol")])
def test_hidden_paracetamol_in_combinations_is_caught(brand, other):
    r = safety.check(brand, other_medicines=[other])
    assert r["safe"] is False and r["duplicate_ingredients"] == [other]


def test_combination_resolves_to_all_ingredients():
    m = get_kb().resolve("Combiflam")
    assert set(m.all_ingredients) == {"ibuprofen", "paracetamol"}


@pytest.mark.parametrize("brand,generic", [("Calcirol", "vitamin d"), ("Pan-40", "pantoprazole")])
def test_brand_corrections(brand, generic):
    assert get_kb().resolve(brand).medicine.name == generic


def test_herbal_syrup_is_not_dextromethorphan():
    assert get_kb().resolve("Koflet") is None


def test_domperidone_not_for_under_12():
    assert safety.check("domperidone", age=10)["safe"] is False

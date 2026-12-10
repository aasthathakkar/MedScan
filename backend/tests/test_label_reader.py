"""Medicines outside the main database: read the label, say what it is and
what to do next, instead of "not in our database"."""

import difflib
from datetime import date

import pytest

from medscan_core import safety
from medscan_core.data_drug_index import DRUG_INDEX
from medscan_core.knowledge import get_kb
from medscan_core.label import analyze_label_text
from medscan_core.label_reader import describe, lookup, read_label
from medscan_core.symptoms import get_model

TODAY = date(2026, 12, 10)

# Text from the back of a real Sibelium strip (Janssen), as OCR reads it
SIBELIUM = """Store at or below 30°C, protected from light.
Keep out of reach and sight of children.
SCHEDULE H PRESCRIPTION DRUG -CAUTION
Not to be sold by retail without the prescription of a Registered Medical Practitioner.
For information on migraine please visit www.mewithoutmigraine.com
janssen Rx 30 Tablets
Flunarizine Dihydrochloride Tablets
Sibelium 10 mg
Each uncoated tablet contains: Flunarizine Dihydrochloride BP
equivalent to Flunarizine 10 mg
Dosage: As directed by the Physician."""


# --- the index itself

def test_index_entries_are_well_formed():
    for name, entry in DRUG_INDEX.items():
        assert name == name.lower().strip(), name
        cls, uses, rx, aliases, caution = entry
        assert cls and isinstance(cls, str), name
        assert uses and all(isinstance(u, str) and u for u in uses), name
        assert isinstance(rx, bool), name
        assert all(a == a.lower() for a in aliases), name
        assert caution is None or caution.endswith("."), name


def test_no_alias_points_to_two_ingredients():
    seen = {}
    for name, (_, _, _, aliases, _) in DRUG_INDEX.items():
        for n in (name, *aliases):
            assert n not in seen or seen[n] == name, f"{n} used by {seen.get(n)} and {name}"
            seen[n] = name


def test_index_has_no_names_close_enough_to_confuse():
    names = [n for n in DRUG_INDEX if " " not in n and len(n) >= 7]
    for a in names:
        for b in names:
            if a < b and a[:2] == b[:2]:
                assert difflib.SequenceMatcher(None, a, b).ratio() < 0.8, (a, b)


def test_prescription_flags_agree_with_main_database():
    kb = get_kb()
    for name, med in kb.medicines.items():
        if name in DRUG_INDEX and DRUG_INDEX[name][2] and not med.requires_prescription:
            # The index may be stricter (Indian schedule H) but never looser
            continue
        if name in DRUG_INDEX:
            assert not (med.requires_prescription and not DRUG_INDEX[name][2]), name


def test_controlled_and_chronic_medicines_are_prescription_only():
    for name in ("alprazolam", "zolpidem", "tramadol", "sertraline", "warfarin", "insulin",
                 "metformin", "amoxicillin", "prednisolone", "levothyroxine", "flunarizine"):
        assert DRUG_INDEX[name][2] is True, name


# --- lookup and describe

@pytest.mark.parametrize("text,expected", [
    ("flunarizine", "flunarizine"),
    ("Flunarizine Dihydrochloride 10 mg", "flunarizine"),
    ("TELMISARTAN TABLETS IP 40MG", "telmisartan"),
    ("acetaminophen", "paracetamol"),
    ("Amoxycillin", "amoxicillin"),
    ("thyroxine sodium", "levothyroxine"),
    ("Glyburide", "glibenclamide"),
])
def test_lookup(text, expected):
    assert lookup(text).name == expected


def test_lookup_unknown():
    assert lookup("Sibelium") is None
    assert lookup("") is None
    assert lookup("tablets 10 mg") is None


def test_describe_reads_naturally():
    assert describe(lookup("flunarizine")) == (
        "Flunarizine is a calcium channel blocker (anti-migraine), usually used for migraine "
        "prevention and vertigo. It needs a prescription.")
    assert describe(lookup("ibuprofen")).startswith("Ibuprofen is an NSAID painkiller")
    assert describe(lookup("sertraline")).startswith("Sertraline is an SSRI")
    assert "sold without a prescription" in describe(lookup("cetirizine"))


# --- reading the label

def test_reads_sibelium_label():
    info = read_label(SIBELIUM)
    assert [h.entry.name for h in info.ingredients] == ["flunarizine"]
    assert info.ingredients[0].strength == "10 mg"
    assert info.prescription_only and info.schedule == "H"
    assert "migraine" in info.mentions


def test_reads_through_ocr_misspellings():
    info = read_label("Flunanzine Dihydrochloride Tablets 10 mg")
    assert [h.entry.name for h in info.ingredients] == ["flunarizine"]
    assert info.ingredients[0].fuzzy and info.ingredients[0].strength == "10 mg"
    assert [h.entry.name for h in read_label("Pantoprazale Sodium 40 mg").ingredients] == ["pantoprazole"]


def test_ordinary_words_are_not_mistaken_for_medicines():
    text = ("Manufactured by Excellent Laboratories Ahmedabad Gujarat. Composition: see "
            "leaflet. Pharmaceuticals Limited. Registered trademark. Protect from moisture.")
    assert read_label(text).ingredients == []


def test_combination_strengths_in_label_order():
    info = read_label("Each film coated tablet contains Amoxycillin Trihydrate IP eq. to "
                      "Amoxycillin 500 mg Potassium Clavulanate Diluted IP eq. to Clavulanic "
                      "Acid 125 mg SCHEDULE H DRUG")
    assert [(h.entry.name, h.strength) for h in info.ingredients] == [
        ("amoxicillin", "500 mg"), ("clavulanic acid", "125 mg")]


@pytest.mark.parametrize("text,schedule", [
    ("SCHEDULE H1 DRUG - WARNING", "H1"),
    ("Schedule X drug", "X"),
    ("Rx only", "Rx"),
    ("To be sold by retail on the prescription of a Registered Medical Practitioner only", "Rx"),
])
def test_prescription_markings(text, schedule):
    info = read_label(text)
    assert info.prescription_only and info.schedule == schedule


def test_no_prescription_marking():
    info = read_label("Cetirizine Tablets IP 10 mg. Store below 25C.")
    assert not info.prescription_only and info.schedule is None


# --- full label analysis

def test_unknown_brand_is_identified_from_its_ingredient():
    r = analyze_label_text(SIBELIUM, TODAY)
    assert r["identified_from"] == "label" and r["identified"]
    assert r["match_method"] == "label_ingredients"
    assert r["medicine_name"] == "Flunarizine"
    assert r["likely_uses"] == ["migraine prevention", "vertigo"]
    assert r["prescription_only"] is True and r["requires_prescription"] is True
    assert r["schedule"] == "H"
    assert r["ingredient_details"][0]["strength"] == "10 mg"
    assert r["summary"].startswith("Flunarizine is a calcium channel blocker")
    kinds = [a["kind"] for a in r["advice"]]
    assert "prescription" in kinds and "pharmacist" in kinds
    assert any("drowsiness" in a["text"] for a in r["advice"])
    assert "Schedule H" in next(a["text"] for a in r["advice"] if a["kind"] == "prescription")


def test_known_medicine_still_uses_full_database():
    r = analyze_label_text("DOLO 650 Paracetamol Tablets IP 650 mg EXP 03/2028", TODAY)
    assert r["identified_from"] == "database" and r["recognized"]
    assert r["prescription_only"] is False
    assert r["expiry_status"] == "valid"
    assert [a["kind"] for a in r["advice"]] == ["check"]


def test_known_medicine_label_marking_wins():
    r = analyze_label_text("Amoxycillin Capsules IP 500 mg SCHEDULE H DRUG EXP 01/2027", TODAY)
    assert r["recognized"] and r["prescription_only"] is True and r["schedule"] == "H"


def test_expired_comes_first():
    r = analyze_label_text("Telmisartan Tablets IP 40 mg Rx EXP 02/2025", TODAY)
    assert r["expiry_status"] == "expired"
    assert r["advice"][0]["kind"] == "stop"
    assert "check" not in [a["kind"] for a in r["advice"]]


def test_nothing_readable_gives_next_steps():
    r = analyze_label_text("Batch No. B1234 Store in a cool dry place", TODAY)
    assert r["identified_from"] == "none" and not r["identified"]
    assert r["medicine_name"] is None and r["prescription_only"] is None
    kinds = [a["kind"] for a in r["advice"]]
    assert kinds[-1] == "pharmacist" and "photo" in kinds


def test_label_mention_without_ingredient():
    r = analyze_label_text("For information on migraine visit our website. SCHEDULE H DRUG", TODAY)
    assert r["identified_from"] == "none"
    assert r["likely_uses"] == ["migraine"] and r["prescription_only"] is True
    assert "migraine" in r["summary"]


def test_empty_text():
    r = analyze_label_text("", TODAY)
    assert r["identified_from"] == "none" and r["advice"]


# --- the same index in the safety check and the symptom checker

def test_safety_check_explains_index_medicine_but_never_says_safe():
    r = safety.check("flunarizine", age=30, other_medicines=["Dolo 650"])
    assert r["recognized"] is False and r["safe"] is None
    assert r["requires_prescription"] is True
    assert r["about"]["uses"] == ["migraine prevention", "vertigo"]
    assert "pharmacist" in r["advice"]


def test_safety_check_unknown_name_still_gives_advice():
    r = safety.check("Sibelium")
    assert r["safe"] is None and "about" not in r
    assert "ingredients" in r["advice"]


def test_symptom_checker_describes_index_medicine_you_have():
    r = get_model().analyze("headache", have=["Flunarizine"])
    mine = r["your_medicines"][0]
    assert mine["verdict"] == "unknown" and mine["fit"] == 0.0
    assert mine["requires_prescription"] is True
    assert "migraine prevention" in mine["message"]
    assert "prescription" in mine["message"]


def test_photo_of_unknown_brand_keeps_brand_and_ingredient(monkeypatch):
    """OCR on the Sibelium strip: show the brand, explain the ingredient."""
    import io

    from PIL import Image

    from medscan_core import ocr

    buf = io.BytesIO()
    Image.new("RGB", (1200, 800), "white").save(buf, format="PNG")

    class FakeReader:
        def readtext(self, path):
            lines = [([[0, 0], [9, 0], [9, 60], [0, 60]], "Sibelium 10 mg", 0.9)]
            for i, line in enumerate(SIBELIUM.splitlines()):
                y = 70 + i * 20
                if "Sibelium" not in line:
                    lines.append(([[0, y], [9, y], [9, y + 12], [0, y + 12]], line, 0.9))
            return lines

    monkeypatch.setattr(ocr, "_get_reader", lambda: FakeReader())
    r = ocr.scan_image(buf.getvalue(), TODAY)
    assert r["label_name"] == "Sibelium 10 mg"
    assert r["medicine_name"] == "Flunarizine" and r["identified_from"] == "label"
    assert r["match_method"] == "label_ingredients"

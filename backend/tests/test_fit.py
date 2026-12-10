"""The fit percentage: how well a medicine fits what the person described,
for someone with no doctor to ask and only the medicines they brought."""
import pytest

from medscan_core.symptoms import get_model, split_symptoms


def run(text, **kw):
    r = get_model().analyze(text, **kw)
    return {m["medicine"]: m for m in r["matches"]}, r


@pytest.mark.parametrize("text", ["fever", "bukhar", "headache", "Fever, headache", "fever headache",
                                  "sir dard aur bukhar", "fever, headache, body ache"])
def test_one_medicine_for_everything_scores_high(text):
    m, _ = run(text)
    assert m["paracetamol"]["fit"] >= 0.8
    assert m["paracetamol"]["misses"] == []


def test_single_symptom_is_not_penalised_for_being_alone():
    """The original complaint: 'fever' alone gave paracetamol 19%."""
    m, _ = run("fever")
    assert m["paracetamol"]["fit"] >= 0.9


def test_each_symptom_gets_a_medicine():
    m, r = run("fever and loose motions")
    assert {c["condition"] for c in r["conditions"]} == {"fever", "diarrhea"}
    assert "paracetamol" in m and "ors" in m
    assert m["paracetamol"]["misses"] == ["diarrhea"]
    assert 0.6 <= m["paracetamol"]["fit"] < 0.9          # helps, but with half of it


def test_first_choice_beats_later_options():
    m, _ = run("headache")
    assert m["paracetamol"]["fit"] > m["ibuprofen"]["fit"] > m["aspirin"]["fit"]


def test_medicine_covering_only_part_ranks_below_one_covering_all():
    m, _ = run("fever, headache")
    assert m["aspirin"]["fit"] < m["paracetamol"]["fit"]
    assert m["aspirin"]["misses"] == ["fever"]


@pytest.mark.parametrize("text", ["throat infection"])
def test_prescription_medicines_are_capped_and_flagged(text):
    m, _ = run(text)
    assert m and all(x["requires_prescription"] and x["fit"] <= 0.6 for x in m.values())


def test_age_leaves_out_unsuitable_medicines_with_reason():
    m, r = run("headache", age=12)
    assert "aspirin" not in m
    assert any(x["medicine"] == "aspirin" and "16" in x["reason"] for x in r["excluded"])
    m, _ = run("headache", age=30)
    assert "aspirin" in m


def test_stomach_pain_leaves_out_nsaids():
    m, r = run("stomach pain")
    assert "ibuprofen" not in m and "diclofenac" not in m
    assert any(x["medicine"] == "ibuprofen" for x in r["excluded"])


def test_unrecognised_symptom_lowers_fit_and_is_named():
    m, r = run("fever, constipation")
    assert r["unmatched"] == ["constipation"]
    assert "constipation" in m["paracetamol"]["misses"]
    assert any("constipation" in n for n in r["notes"])


def test_filler_is_not_a_symptom():
    _, r = run("fever, since yesterday")
    assert [c["condition"] for c in r["conditions"]] == ["fever"]
    assert r["unmatched"] == []


def test_split_symptoms():
    assert split_symptoms("fever, headache and loose motions") == ["fever", "headache", "loose motions"]
    assert split_symptoms("fever 101.5") == ["fever 101.5"]
    assert split_symptoms("sir dard aur bukhar") == ["sir dard", "bukhar"]


def test_fit_is_between_0_and_1_and_sorted():
    for text in ["fever", "cough and cold", "acidity", "vomiting and loose motions", "sore throat"]:
        _, r = run(text)
        values = [x["fit"] for x in r["matches"]]
        assert values == sorted(values, reverse=True)
        assert all(0 < v < 1 for v in values)


# -- medicines the person already has ---------------------------------------

def yours(text, have, **kw):
    _, r = run(text, have=have, **kw)
    return {y["name"]: y for y in r["your_medicines"]}, r


def test_brand_is_judged_by_its_ingredient():
    y, _ = yours("fever", ["Crocin", "Dolo 650"])
    assert y["Crocin"]["verdict"] == "good_fit" and y["Crocin"]["ingredients"] == ["paracetamol"]
    assert y["Dolo 650"]["fit"] >= 0.9


def test_medicine_for_something_else_says_so():
    y, _ = yours("loose motions", ["Crocin", "ORS"])
    assert y["ORS"]["verdict"] == "good_fit"
    assert y["Crocin"]["verdict"] == "not_for_this" and y["Crocin"]["fit"] == 0
    assert "loose motions" in y["Crocin"]["message"]


def test_unknown_medicine_is_not_guessed():
    y, _ = yours("fever", ["Xyzzol"])
    assert y["Xyzzol"]["verdict"] == "unknown" and y["Xyzzol"]["fit"] == 0


def test_duplicate_ingredient_between_your_medicines_is_warned():
    _, r = yours("fever and headache", ["Crocin", "Combiflam"])
    assert any("paracetamol" in n and "only one" in n for n in r["notes"])


def test_your_medicine_unsuitable_for_age_or_stomach():
    y, _ = yours("headache", ["Disprin"], age=10)
    assert y["Disprin"]["verdict"] == "avoid" and "16" in y["Disprin"]["message"]
    y, _ = yours("acidity and stomach pain", ["Combiflam", "Pan 40"])
    assert y["Combiflam"]["verdict"] == "avoid"
    assert y["Pan 40"]["verdict"] == "good_fit"


def test_prescription_medicine_you_have_is_flagged():
    y, _ = yours("throat infection", ["Amoxicillin"])
    assert y["Amoxicillin"]["requires_prescription"]
    assert "prescri" in y["Amoxicillin"]["message"]


def test_emergency_ignores_your_medicines():
    _, r = run("chest pain", have=["Crocin"])
    assert r["reason"] == "urgent" and r["your_medicines"] == []


def test_combination_is_slightly_below_single_ingredient():
    y, _ = yours("fever, headache", ["Crocin", "Combiflam"])
    assert y["Combiflam"]["verdict"] == "good_fit"
    assert y["Combiflam"]["fit"] < y["Crocin"]["fit"]
    assert "alone is usually enough" in y["Combiflam"]["message"]

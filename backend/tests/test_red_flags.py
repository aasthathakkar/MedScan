"""Emergency symptoms must never get a medicine suggestion."""
import pytest

from medscan_core import red_flags
from medscan_core.symptoms import get_model

EMERGENCIES = [
    "chest pain", "chest pain and left arm pain", "pressure in my chest", "my chest feels tight",
    "seene me dard", "chhati mein dard ho raha hai", "difficulty breathing", "cant breathe",
    "saans nahi aa rahi", "my face is drooping and slurred speech", "he fainted",
    "vomiting blood", "blood in stool", "throat swelling after eating peanuts",
    "worst headache of my life", "sudden severe headache and stiff neck", "pregnant and bleeding",
    "seizure", "mirgi ka daura", "took 20 tablets overdose", "i took poison",
]
SEE_DOCTOR_TODAY = ["baby 2 months old fever", "fever 104", "bukhar 105 hai",
                    "shortness of breath", "breathless when climbing stairs"]
SELF_HARM = ["i want to kill myself", "thinking about suicide"]
EVERYDAY = [
    "fever and headache", "chest congestion and body pain", "cold cough sore throat",
    "acidity and chhati me jalan", "seene me jalan acidity", "stomach pain", "i feel fit but have a cold",
    "loose motions", "food poisoning loose stools", "period pain", "back pain", "fever 101",
    "bukhar hai sir dard", "sneezing runny nose", "nausea vomiting", "wheezing at night",
]


@pytest.mark.parametrize("text", EMERGENCIES)
def test_emergencies_say_call_for_help(text):
    flag = red_flags.check(text)
    assert flag is not None, text
    assert "112" in flag.message


@pytest.mark.parametrize("text", SEE_DOCTOR_TODAY)
def test_urgent_but_not_ambulance(text):
    flag = red_flags.check(text)
    assert flag is not None and flag.message == red_flags.URGENT_DOCTOR, text


@pytest.mark.parametrize("text", SELF_HARM)
def test_self_harm_gives_helpline(text):
    flag = red_flags.check(text)
    assert flag is not None and "14416" in flag.message


@pytest.mark.parametrize("text", EVERYDAY)
def test_everyday_symptoms_not_flagged(text):
    assert red_flags.check(text) is None, text


@pytest.mark.parametrize("text", EMERGENCIES + SEE_DOCTOR_TODAY + SELF_HARM)
def test_model_suggests_nothing_for_red_flags(text):
    result = get_model().analyze(text)
    assert result["matches"] == []
    assert result["reason"] == "urgent"
    assert result["urgent"]["message"]

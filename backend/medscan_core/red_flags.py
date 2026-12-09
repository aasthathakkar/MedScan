"""
Emergency ("red flag") symptoms.

These are checked with fixed rules BEFORE the symptom model runs. If any
matches, MedScan suggests no medicine and tells the person to get help now.
A statistical model must never be the thing standing between someone with
chest pain and an ambulance, so this list is deliberately broad: a false
alarm costs a sentence, a miss could cost a life.

Covers English and common Hinglish. Numbers are for India:
112 = emergency, 108 = ambulance, 14416 = Tele-MANAS (mental health, 24x7).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

EMERGENCY = ("These symptoms can be serious. Please get medical help now: call 112 "
             "(or 108 for an ambulance), or go to the nearest hospital. "
             "Don't wait to see if it passes.")
POISONING = ("Please get help now: call 112, or go to the nearest hospital's emergency "
             "department. Take the medicine strip or bottle with you.")
MENTAL_HEALTH = ("You don't have to go through this alone. Please talk to someone now: "
                 "call Tele-MANAS on 14416 (free, 24x7, many languages), "
                 "or 112 if you are in immediate danger.")
URGENT_DOCTOR = ("This needs a doctor today, not a medicine from home. "
                 "Please see a doctor or go to a hospital as soon as you can.")

# (flag, message, patterns). Patterns run on lower-cased text with spaces collapsed.
_RULES: List[Tuple[str, str, List[str]]] = [
    ("self_harm", MENTAL_HEALTH, [
        r"suicid", r"kill (my ?self|myself)", r"end (my|this) life", r"want to die", r"self[- ]?harm",
        r"hurt(ing)? myself", r"khud ?kushi", r"mar(na)? jaana? chah", r"jeena nahi",
    ]),
    ("poisoning", POISONING, [
        r"overdos", r"took (too many|a lot of|\d+) (pills|tablets|tabs)", r"(?<!food )poison", r"zeh(e)?r",
        r"swallowed (bleach|acid|phenyl|kerosene|rat)", r"pi (liya|li) (phenyl|bleach|kerosene)",
    ]),
    ("chest_pain", EMERGENCY, [
        r"chest ?(pain|ache|aching|hurts?|hurting|tightness|pressure|heaviness)",
        r"chest (is |feels |feel )?(hurting|tight|heavy|painful|squeez)",
        r"(pain|ache|tightness|pressure|heaviness) (in|on|across) (my |the )?chest",
        r"\b(seen[ae]|seene|chhati|chhaati|chati|chaati)\b.{0,12}\b(dard|dukh|bhaari|bhari|pain)",
        r"heart attack", r"dil (ka )?daura",
    ]),
    ("breathing", EMERGENCY, [
        r"(difficult(y)?|trouble|struggl\w*|can'?t|cannot|unable|not able)( in| to)? (breath|take a breath)",
        r"gasping", r"(lips|face) (are |is |turning )?blue",
        r"saa?ns\b.{0,25}\b(nahi aa|nahi le|ruk)", r"dam ghut",
    ]),
    ("breathless", URGENT_DOCTOR, [
        r"short(ness)? of breath", r"breathless", r"out of breath", r"hard to breathe",
        r"saa?ns\b.{0,25}\b(dikkat|takleef|taklif|problem|phool|fool|tang)",
    ]),
    ("stroke", EMERGENCY, [
        r"slurred speech", r"face (is )?droop", r"drooping face", r"can'?t (speak|talk) properly",
        r"(one|1) side (of )?(my |the )?(body|face)?.{0,15}(weak|numb|paraly|not moving)",
        r"\bparaly", r"lakwa", r"laqwa",
    ]),
    ("unconscious", EMERGENCY, [
        r"unconscious", r"not waking", r"won'?t wake", r"passed out", r"\bfaint(ed|ing)?\b", r"collapsed",
        r"behosh", r"hosh (nahi|kho)",
    ]),
    ("seizure", EMERGENCY, [
        r"seizure", r"convulsion", r"\bfits\b", r"\bfit (aaya|aya|aa gaya|pada)", r"\bdaura\b", r"\bdaure\b", r"mirgi",
    ]),
    ("bleeding", EMERGENCY, [
        r"(vomit\w*|throw\w* up|ulti)\b.{0,20}\b(blood|khoon)",
        r"(blood|khoon)\b.{0,20}\b(vomit|ulti|stool|potty|latrine|urine|peshab|pishab|sputum|cough)",
        r"cough\w*( up)? blood", r"black (tarry )?stool", r"bleeding (heavily|a lot|won'?t stop|nahi ruk)",
        r"pregnan\w*.{0,40}bleed", r"bleed\w*.{0,40}pregnan",
    ]),
    ("allergic_reaction", EMERGENCY, [
        r"(throat|tongue|lips?|face) (is |are |has )?swell", r"swell\w* (of|in|on) (my |the )?(throat|tongue|lips|face)",
        r"can'?t swallow", r"anaphyla",
    ]),
    ("severe_headache", EMERGENCY, [
        r"worst headache", r"sudden (and )?(severe|very bad|terrible) headache", r"thunderclap",
        r"stiff neck", r"neck (is )?stiff",
    ]),
    ("infant_fever", URGENT_DOCTOR, [
        r"(newborn|new born|infant|\b[0-3] ?(month|months|mahine|mahina)\b).{0,40}(fever|bukhar|temperature)",
        r"(fever|bukhar|temperature).{0,40}(newborn|new born|infant|\b[0-3] ?(month|months|mahine|mahina)\b)",
    ]),
    ("very_high_fever", URGENT_DOCTOR, [
        r"\b10[4-9](\.\d)? ?(°|deg|degree|f\b)", r"(fever|bukhar|temperature)\D{0,15}\b10[4-9]\b",
        r"\b4[0-2](\.\d)? ?(°|deg|degree) ?c",
    ]),
]

_COMPILED = [(flag, msg, [re.compile(p) for p in pats]) for flag, msg, pats in _RULES]


@dataclass(frozen=True)
class RedFlag:
    flag: str       # e.g. "chest_pain"
    message: str    # what to tell the person
    matched: str    # the text that triggered it


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def check(text: str) -> Optional[RedFlag]:
    """The first emergency rule the text matches, or None."""
    t = _normalize(text)
    if not t:
        return None
    for flag, msg, patterns in _COMPILED:
        for p in patterns:
            m = p.search(t)
            if m:
                return RedFlag(flag=flag, message=msg, matched=m.group(0))
    return None
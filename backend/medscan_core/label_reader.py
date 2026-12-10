"""
Reading the rest of a medicine label: ingredients, strength, prescription
status, and what the label says it's for.

Used when a strip isn't one of the medicines in the main knowledge base. The
goal is that a scan never ends in "not in our database": MedScan says what
the medicine most likely is, whether it needs a prescription, and what the
person should do next.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

from .data_drug_index import DRUG_INDEX
from .knowledge import normalize

_STRENGTH_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(mg|mcg|µg|ug|g|ml|iu|%)\b", re.I)

_PRESCRIPTION_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("H1", re.compile(r"schedule\s*h\s*1\b|schedule\s*h1\b", re.I)),
    ("X", re.compile(r"schedule\s*x\b", re.I)),
    ("H", re.compile(r"schedule\s*h\b", re.I)),
    ("Rx", re.compile(r"(^|\s)rx(\s|$)", re.I)),
    ("Rx", re.compile(r"prescription\s+(drug|only|medicine)", re.I)),
    ("Rx", re.compile(r"not\s+to\s+be\s+sold\s+by\s+retail\s+without", re.I)),
    ("Rx", re.compile(r"sold\s+by\s+retail\s+on\s+the\s+prescription", re.I)),
]

# Conditions a label may mention ("For information on migraine...")
_MENTIONS = ["migraine", "vertigo", "hypertension", "high blood pressure", "diabetes", "fever",
             "allergy", "allergic", "asthma", "cough", "cold", "acidity", "heartburn", "ulcer",
             "infection", "epilepsy", "seizure", "depression", "anxiety", "insomnia", "thyroid",
             "cholesterol", "nausea", "vomiting", "diarrhoea", "diarrhea", "constipation", "arthritis",
             "gout", "malaria", "fungal", "worm", "angina", "heart failure", "motion sickness",
             "contraception", "contraceptive", "anaemia", "anemia", "pain relief", "painkiller"]
_MENTION_RES = [(m, re.compile(r"\b" + re.escape(m) + r"\b", re.I)) for m in _MENTIONS]
_MENTION_LABEL = {"allergic": "allergy", "seizure": "seizures", "diarrhea": "loose motions",
                  "diarrhoea": "loose motions", "anemia": "anaemia", "contraceptive": "contraception",
                  "hypertension": "high blood pressure", "painkiller": "pain relief"}


@dataclass(frozen=True)
class IndexEntry:
    name: str
    drug_class: str
    uses: Tuple[str, ...]
    prescription_only: bool
    aliases: Tuple[str, ...] = ()
    caution: Optional[str] = None

    def to_dict(self) -> dict:
        return {"name": self.name, "class": self.drug_class, "uses": list(self.uses),
                "prescription_only": self.prescription_only, "caution": self.caution}


@dataclass
class IngredientHit:
    entry: IndexEntry
    matched_text: str
    strength: Optional[str] = None
    fuzzy: bool = False

    def to_dict(self) -> dict:
        return {**self.entry.to_dict(), "strength": self.strength, "matched_text": self.matched_text,
                "read_approximately": self.fuzzy}


@dataclass
class LabelInfo:
    ingredients: List[IngredientHit] = field(default_factory=list)
    prescription_only: bool = False
    schedule: Optional[str] = None          # "H", "H1", "X" or "Rx"
    mentions: List[str] = field(default_factory=list)


@lru_cache(maxsize=1)
def _index() -> Tuple[Dict[str, IndexEntry], Dict[str, str], List[Tuple[str, re.Pattern]], Dict[str, str]]:
    entries: Dict[str, IndexEntry] = {}
    names: Dict[str, str] = {}             # normalized name or alias -> generic
    for generic, (cls, uses, rx, aliases, caution) in DRUG_INDEX.items():
        entries[generic] = IndexEntry(generic, cls, tuple(uses), rx, tuple(aliases), caution)
        for n in (generic, *aliases):
            names.setdefault(normalize(n), generic)
    # Longest names first, so "amlodipine besylate" wins over "amlodipine"
    patterns = [(n, re.compile(r"\b" + re.escape(n) + r"\b"))
                for n in sorted(names, key=len, reverse=True) if len(n) >= 4]
    # Single long words, for matching OCR misreadings ("flunanzine")
    fuzzy = {n: g for n, g in names.items() if " " not in n and len(n) >= 7}
    return entries, names, patterns, fuzzy


def lookup(name: str) -> Optional[IndexEntry]:
    """Index entry for an ingredient name, salt form or other spelling."""
    entries, names, _, _ = _index()
    n = normalize(name)
    n = _STRENGTH_RE.sub(" ", n)
    n = re.sub(r"\b(tablets?|tabs?|capsules?|caps?|syrup|ip|bp|usp)\b", " ", n)
    n = re.sub(r"\s+", " ", n).strip()
    if n in names:
        return entries[names[n]]
    # "Flunarizine Dihydrochloride" -> try the words one by one
    for word in n.split():
        if word in names and len(word) >= 5:
            return entries[names[word]]
    return None


def _strength_of(text: str, name: str) -> Optional[str]:
    """Strength printed after any mention of `name` ("Amoxycillin ... 500 mg")."""
    for m in re.finditer(re.escape(name), text):
        s = _STRENGTH_RE.search(text[m.end():m.end() + 70])
        if s:
            return f"{s.group(1)} {s.group(2).lower().replace('ug', 'mcg').replace('µg', 'mcg')}"
    return None


def read_label(text: str) -> LabelInfo:
    """Ingredients, prescription status and condition mentions in label text."""
    info = LabelInfo()
    if not text:
        return info
    entries, _, patterns, fuzzy = _index()
    t = normalize(text)
    t_strength = re.sub(r"\s+", " ", text.lower())  # keeps "10 mg" / "0.5 mg" intact

    found: Dict[str, IngredientHit] = {}
    first_pos: Dict[str, int] = {}
    taken: List[Tuple[int, int]] = []
    for name, pat in patterns:
        for m in pat.finditer(t):
            if any(a <= m.start() < b for a, b in taken):
                continue                       # part of a longer name already matched
            generic = _index()[1][name]
            taken.append((m.start(), m.end()))
            first_pos[generic] = min(first_pos.get(generic, m.start()), m.start())
            if generic not in found:
                found[generic] = IngredientHit(entries[generic], name,
                                               _strength_of(t_strength, name.split()[0]))
    # OCR misreadings: compare long words with the index ("Flunanzine" -> flunarizine).
    # Same first two letters and a close spelling, so different drugs don't get confused.
    for m in re.finditer(r"[a-z]{7,}", t):
        word = m.group(0)
        if word in fuzzy or any(a <= m.start() < b for a, b in taken):
            continue
        candidates = [n for n in fuzzy if n[:2] == word[:2]]
        close = difflib.get_close_matches(word, candidates, n=1, cutoff=0.8)
        if close:
            generic = fuzzy[close[0]]
            if generic not in found:
                first_pos[generic] = m.start()
                found[generic] = IngredientHit(entries[generic], word, _strength_of(t_strength, word),
                                               fuzzy=True)
    info.ingredients = sorted(found.values(), key=lambda h: first_pos.get(h.entry.name, 0))

    for schedule, pat in _PRESCRIPTION_PATTERNS:
        if pat.search(text) or pat.search(t):
            info.prescription_only = True
            info.schedule = info.schedule or schedule
    mentions = []
    for word, pat in _MENTION_RES:
        if pat.search(t):
            label = _MENTION_LABEL.get(word, word)
            if label not in mentions:
                mentions.append(label)
    info.mentions = mentions
    return info


def _article(phrase: str) -> str:
    first = phrase.split()[0]
    if first.isupper() and len(first) > 1:          # acronyms: "an NSAID", "an SSRI", "a DPP-4"
        return "an" if first[0] in "AEFHILMNORSX" else "a"
    return "an" if first[0].lower() in "aeiou" else "a"


def describe(entry: IndexEntry, with_status: bool = True) -> str:
    """What this ingredient is and what it's usually for, plus (by default)
    whether it needs a prescription."""
    uses = list(entry.uses)
    use_text = uses[0] if len(uses) == 1 else ", ".join(uses[:-1]) + " and " + uses[-1]
    status = ("It needs a prescription." if entry.prescription_only
              else "It's sold without a prescription.")
    text = (f"{entry.name[0].upper() + entry.name[1:]} is {_article(entry.drug_class)} "
            f"{entry.drug_class}, usually used for {use_text}.")
    return f"{text} {status}" if with_status else text

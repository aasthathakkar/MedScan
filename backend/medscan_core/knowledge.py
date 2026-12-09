"""
Knowledge base: one record per generic medicine.

Merges the two curated data files (`data_medicines.py`, `data_ingredients.py`)
into a single in-memory index, so lookups need no database or network call.
Brand names and aliases resolve to their generic, which is what makes the
safety checks work on whatever name a person actually has on the strip
("Dolo 650", "Ecosprin", "Pan-40").
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Dict, Iterable, List, Optional, Tuple

from .data_combinations import COMBINATIONS
from .data_ingredients import INGREDIENTS
from .data_medicines import MEDICINES

# Words that commonly sit next to a medicine name on a strip or in a query but
# are not part of the name ("Dolo 650 tablets IP" -> "dolo").
_NOISE_WORDS = {
    "tablet", "tablets", "tab", "tabs", "capsule", "capsules", "cap", "caps",
    "syrup", "suspension", "drops", "injection", "gel", "cream", "ointment",
    "ip", "bp", "usp", "strip", "strips", "mg", "mcg", "ml", "g", "iu",
    "sr", "er", "xr", "dt", "od",
}
_DOSE_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|%)?\b")
_NON_NAME_CHARS = re.compile(r"[^a-z0-9&\s]")

# Interaction entries in the data that name a class of drugs rather than one
# drug. A specific medicine is treated as part of the class when listed here.
INTERACTION_CLASSES: Dict[str, set] = {
    "blood pressure medicines": {"amlodipine"},
}

_PRESCRIPTION_RE = re.compile(r"prescri", re.I)


def normalize(text: str) -> str:
    """Lowercase, hyphens and punctuation to spaces (keeping &), collapse
    whitespace. "D-Cold Total" and "d cold total" normalize the same."""
    t = _NON_NAME_CHARS.sub(" ", (text or "").lower())
    return re.sub(r"\s+", " ", t).strip()


def core_name(text: str) -> str:
    """Normalized name with doses and packaging words removed."""
    t = _DOSE_RE.sub(" ", normalize(text))
    words = [w for w in t.split() if w not in _NOISE_WORDS]
    return " ".join(words)


def _dedupe(items: Iterable[str]) -> List[str]:
    seen, out = set(), []
    for item in items:
        if not item:
            continue
        key = re.sub(r"[^a-z0-9]", "", item.lower())
        if key and key not in seen:
            seen.add(key)
            out.append(item)
    return out


@dataclass(frozen=True)
class Medicine:
    name: str
    aliases: Tuple[str, ...] = ()
    brands: Tuple[str, ...] = ()
    treats: Tuple[str, ...] = ()
    side_effects: Tuple[str, ...] = ()
    warnings: Tuple[str, ...] = ()
    min_age: Optional[int] = None
    interactions: Tuple[str, ...] = ()

    @property
    def requires_prescription(self) -> bool:
        return any(_PRESCRIPTION_RE.search(w) for w in self.warnings)

    @property
    def all_names(self) -> Tuple[str, ...]:
        return (self.name,) + self.aliases + self.brands

    def to_dict(self) -> dict:
        """Public shape. `aka` is kept for the existing web frontend."""
        return {
            "name": self.name,
            "aliases": list(self.aliases),
            "brands": list(self.brands),
            "aka": list(self.aliases) + list(self.brands),
            "treats": list(self.treats),
            "side_effects": list(self.side_effects),
            "warnings": list(self.warnings),
            "min_age": self.min_age,
            "interactions": list(self.interactions),
            "requires_prescription": self.requires_prescription,
        }


@dataclass(frozen=True)
class Match:
    medicine: Medicine     # the (first known) active ingredient
    matched_text: str      # the KB term that matched, e.g. "dolo"
    kind: str              # "generic" | "alias" | "brand" | "combination"
    ingredients: Tuple[str, ...] = ()   # every active ingredient, for combination products

    @property
    def all_ingredients(self) -> Tuple[str, ...]:
        return self.ingredients or (self.medicine.name,)


@dataclass
class KnowledgeBase:
    medicines: Dict[str, Medicine]
    combinations: Dict[str, Tuple[str, ...]] = field(default_factory=dict)  # brand -> ingredients
    _terms: Dict[str, Tuple[str, str]] = field(default_factory=dict)  # term -> (generic, kind)

    def __post_init__(self) -> None:
        # Combination brands first, so a single-ingredient brand list can never
        # shadow them (e.g. "combiflam" must resolve to ibuprofen + paracetamol).
        for brand, ingredients in self.combinations.items():
            known = [i for i in ingredients if i in self.medicines]
            if not known:
                raise ValueError(f"Combination {brand!r} has no ingredient in the knowledge base")
            self._terms[normalize(brand)] = (known[0], "combination")
        for med in self.medicines.values():
            for term, kind in ([(med.name, "generic")]
                               + [(a, "alias") for a in med.aliases]
                               + [(b, "brand") for b in med.brands]):
                key = normalize(term)
                # First writer wins: generic/alias entries are added before
                # brands of later medicines can shadow them.
                if key and key not in self._terms:
                    self._terms[key] = (med.name, kind)
        # Longest terms first so "dolo 650" wins over "dolo", "rantac d" over "rantac".
        self._search_order = sorted(self._terms, key=len, reverse=True)
        self._patterns = {
            t: re.compile(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])")
            for t in self._search_order
        }

    # -- lookups -------------------------------------------------------------

    def get(self, generic: str) -> Optional[Medicine]:
        return self.medicines.get(normalize(generic))

    def resolve(self, name: str) -> Optional[Match]:
        """Resolve a medicine name as a person would type or say it.

        Tries an exact match on the name, then on the name with dose and
        packaging words removed, then looks for a known name as a whole word
        inside it ("Crocin Advance 500" -> paracetamol). Never matches on a
        fragment shorter than 3 letters, so "pa" does not become paracetamol.
        """
        for candidate in (normalize(name), core_name(name)):
            if len(re.sub(r"[^a-z]", "", candidate)) < 3:
                continue
            hit = self._terms.get(candidate)
            if hit:
                return self._match(candidate)
        found = self.find_in_text(name)
        return found[0] if found else None

    def _match(self, term: str) -> Match:
        generic, kind = self._terms[term]
        return Match(self.medicines[generic], term, kind, tuple(self.combinations.get(term, ())))

    def find_in_text(self, text: str) -> List[Match]:
        """All KB medicines named anywhere in free text (e.g. OCR output).

        Generic and alias hits come before brand hits: an ingredient printed on
        a strip ("Paracetamol IP 650 mg") is stronger evidence than a brand.
        """
        t = normalize(text)
        hits: Dict[str, Match] = {}
        for term in self._search_order:
            if len(term.replace(" ", "")) < 3:
                continue
            if self._patterns[term].search(t):
                generic, kind = self._terms[term]
                key = term if kind == "combination" else generic
                prev = hits.get(key)
                if prev is None or (prev.kind == "brand" and kind != "brand"):
                    hits[key] = self._match(term)
        rank = {"generic": 0, "alias": 0, "combination": 1, "brand": 2}
        return sorted(hits.values(), key=lambda m: (rank[m.kind], t.find(m.matched_text)))

    def search(self, query: str = "", limit: int = 20) -> List[Medicine]:
        """Search by name, brand, alias or condition treated."""
        q = normalize(query)
        meds = sorted(self.medicines.values(), key=lambda m: m.name)
        if not q:
            return meds[:limit]
        scored = []
        for med in meds:
            names = [normalize(n) for n in med.all_names]
            if q in names:
                score = 0
            elif any(n.startswith(q) for n in names):
                score = 1
            elif any(q in n for n in names):
                score = 2
            elif any(q in normalize(c) for c in med.treats):
                score = 3
            else:
                continue
            scored.append((score, med.name, med))
        return [m for _, _, m in sorted(scored)][:limit]

    def in_class(self, generic: str, class_name: str) -> bool:
        return generic in INTERACTION_CLASSES.get(normalize(class_name), set())


def _build() -> Dict[str, Medicine]:
    combo_keys = {normalize(b) for b in COMBINATIONS}
    names = list(dict.fromkeys(list(INGREDIENTS) + list(MEDICINES)))
    out: Dict[str, Medicine] = {}
    for name in names:
        ing = INGREDIENTS.get(name, {})
        med = MEDICINES.get(name, {})
        aliases = _dedupe(ing.get("also_known_as", []))
        alias_keys = {normalize(a) for a in aliases}
        brands = _dedupe(list(ing.get("brand_names", []))
                         + [a for a in med.get("aka", []) if normalize(a) not in alias_keys])
        ages = [a for a in (ing.get("min_age"), med.get("min_age")) if a is not None]
        out[normalize(name)] = Medicine(
            name=normalize(name),
            aliases=tuple(aliases),
            brands=tuple(b for b in brands
                         if normalize(b) != normalize(name) and normalize(b) not in combo_keys),
            treats=tuple(_dedupe(list(ing.get("treats", [])) + list(med.get("treats", [])))),
            side_effects=tuple(_dedupe(list(ing.get("side_effects", [])) + list(med.get("side_effects", [])))),
            warnings=tuple(_dedupe(list(ing.get("warnings", [])) + list(med.get("warnings", [])))),
            # When the two files disagree, the stricter age limit wins.
            min_age=max(ages) if ages else None,
            interactions=tuple(_dedupe(list(ing.get("interactions", [])) + list(med.get("interactions", [])))),
        )
    return out


@lru_cache(maxsize=1)
def get_kb() -> KnowledgeBase:
    return KnowledgeBase(_build(), {normalize(b): tuple(normalize(i) for i in ing)
                                    for b, ing in COMBINATIONS.items()})
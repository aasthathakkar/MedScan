"""
Rule-based safety checks: age limits, known interactions, duplicate ingredients.

Every name (the medicine being checked and the other medicines) is resolved to
its generic first, so brand names work: checking ibuprofen against "Ecosprin"
finds the aspirin interaction, and "Crocin" plus "Dolo 650" is flagged as a
double dose of paracetamol.
"""

from __future__ import annotations

import re
from typing import List, Optional

from .label_reader import describe, lookup
from .knowledge import Match, Medicine, get_kb, normalize


def _word_in(needle: str, haystack: str) -> bool:
    return bool(re.search(r"(?<![a-z0-9])" + re.escape(needle) + r"(?![a-z0-9])", haystack))


def _interaction_hit(listed: str, other_text: str, other: Optional[Medicine]) -> bool:
    """Does an interaction entry (e.g. "warfarin", "blood pressure medicines")
    refer to the other medicine?"""
    kb = get_kb()
    listed_n = normalize(listed)
    if other is not None and kb.in_class(other.name, listed_n):
        return True
    names = [normalize(other_text)]
    if other is not None:
        names += [normalize(n) for n in other.all_names]
    for name in names:
        if len(re.sub(r"[^a-z]", "", name)) < 3:
            continue
        if _word_in(name, listed_n) or _word_in(listed_n, name):
            return True
    return False


def _describe(match: Optional[Match]) -> Optional[dict]:
    if match is None:
        return None
    return {"generic": match.medicine.name, "matched_text": match.matched_text,
            "match_type": match.kind, "ingredients": list(match.all_ingredients)}


def _known(match: Optional[Match]) -> List[Medicine]:
    """Knowledge-base records for every active ingredient of a match."""
    if match is None:
        return []
    kb = get_kb()
    return [m for m in (kb.get(i) for i in match.all_ingredients) if m is not None]


def _union(lists) -> List[str]:
    out: List[str] = []
    for items in lists:
        for item in items:
            if item not in out:
                out.append(item)
    return out


def check(medicine: str,
          age: Optional[int] = None,
          other_medicines: Optional[List[str]] = None) -> dict:
    """Combine age limits, interactions, duplicate ingredients and warnings.

    Combination products (Combiflam, Sinarest, ...) are checked on every
    ingredient they contain. `safe` is True only when the medicine is
    recognized and no rule fired. It is None (unknown) when the medicine is
    not in the knowledge base: unrecognized never means safe.
    """
    kb = get_kb()
    others = [o for o in (other_medicines or []) if o and o.strip()]
    match = kb.resolve(medicine)

    base = {
        "medicine": medicine,
        "recognized": match is not None,
        "resolved_as": _describe(match),
        "safe": None,
        "warnings": [],
        "side_effects": [],
        "interactions": [],
        "interaction_details": [],
        "duplicate_ingredients": [],
        "unrecognized_other_medicines": [],
        "min_age": None,
        "requires_prescription": None,
        "known_interactions": [],
    }
    if match is None:
        base["unrecognized_other_medicines"] = [o for o in others if kb.resolve(o) is None]
        entry = lookup(medicine)
        if entry:
            # Not in the full database, but we know what the ingredient is
            base["about"] = {**entry.to_dict(), "summary": describe(entry, with_status=False)}
            base["requires_prescription"] = entry.prescription_only
            if entry.caution:
                base["warnings"] = [entry.caution]
            base["advice"] = ("MedScan knows what this is but doesn't have its full interaction "
                              "data, so it can't say it's safe with your other medicines. "
                              + ("It's a prescription medicine: take it only if a doctor "
                                 "prescribed it for you. " if entry.prescription_only else "")
                              + "A pharmacist can check it against everything you take.")
        else:
            base["advice"] = ("MedScan doesn't know this medicine. Check the ingredients printed "
                              "on the strip (\"Each tablet contains...\") and search for those, "
                              "or ask a pharmacist.")
        return base

    meds = _known(match)
    ingredients = match.all_ingredients
    warnings = _union(m.warnings for m in meds)
    ages = [m.min_age for m in meds if m.min_age is not None]
    min_age = max(ages) if ages else None
    interactions: List[str] = []
    details: List[dict] = []
    duplicates: List[str] = []
    unrecognized: List[str] = []
    safe = True

    if age is not None and min_age is not None and age < min_age:
        warnings.insert(0, f"Not recommended under age {min_age}.")
        safe = False

    for other in others:
        other_match = kb.resolve(other)
        other_meds = _known(other_match)
        if other_match is None:
            unrecognized.append(other)
            other_meds = []
        other_ingredients = other_match.all_ingredients if other_match else ()

        shared = [i for i in ingredients if i in other_ingredients]
        if shared:
            msg = (f"{other} contains the same active ingredient ({', '.join(shared)}). "
                   f"Taking both doubles the dose.")
            duplicates.append(other)
            interactions.append(msg)
            details.append({"with": other, "resolved_as": other_match.medicine.name,
                            "ingredients": list(other_ingredients),
                            "type": "duplicate_ingredient", "reason": msg})
            safe = False
            continue

        reasons = []
        for med in meds:
            candidates = other_meds or [None]
            reasons += [f"{med.name} lists an interaction with {listed}"
                        for listed in med.interactions
                        if any(_interaction_hit(listed, other, om) for om in candidates)]
        for om in other_meds:
            reasons += [f"{om.name} lists an interaction with {listed}"
                        for listed in om.interactions
                        if any(_interaction_hit(listed, medicine, med) for med in meds)]
        reasons = _union([reasons])
        if reasons:
            interactions.append(f"Possible interaction with {other}.")
            details.append({"with": other,
                            "resolved_as": other_match.medicine.name if other_match else None,
                            "ingredients": list(other_ingredients),
                            "type": "interaction", "reason": "; ".join(reasons)})
            safe = False

    unrecognized = [o for o in unrecognized
                    if not any(o == d["with"] for d in details)]
    if unrecognized:
        warnings.append("Could not check interactions with "
                        + ", ".join(unrecognized)
                        + " (not in MedScan's database). Ask a pharmacist.")
    unknown_parts = [i for i in ingredients if kb.get(i) is None]
    if unknown_parts:
        warnings.append("Also contains " + ", ".join(unknown_parts)
                        + ", which MedScan has no safety data for.")

    base.update({
        "safe": safe,
        "warnings": warnings,
        "side_effects": _union(m.side_effects for m in meds),
        "interactions": interactions,
        "interaction_details": details,
        "duplicate_ingredients": duplicates,
        "unrecognized_other_medicines": unrecognized,
        "min_age": min_age,
        "requires_prescription": any(m.requires_prescription for m in meds),
        "known_interactions": _union(m.interactions for m in meds),
    })
    return base
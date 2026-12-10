"""
Identify a medicine and its expiry from label text.

Works on any text read off a strip or box: OCR output from `ocr.py`, or text
an AI agent read from a photo with its own vision. Agents with vision should
send the text here rather than the image, since it is faster and cheaper.

Three levels of answer, best first:
  1. "database": the medicine is in the main knowledge base. Full safety data.
  2. "label":    not in the main knowledge base, but its active ingredient is
                 printed on the label and is in the ingredient index
                 (data_drug_index.py). MedScan says what it is, what it's
                 usually for and whether it needs a prescription.
  3. "none":     nothing readable. MedScan says how to get a better photo and
                 suggests a pharmacist.
Every answer carries `advice`: plain next steps for the person.
"""

from __future__ import annotations

from datetime import date
from typing import List, Optional

from .expiry import parse_expiry
from .knowledge import get_kb
from .label_reader import describe, lookup, read_label

SCHEDULE_TEXT = {
    "H": "Schedule H (prescription only)",
    "H1": "Schedule H1 (prescription only, strictly controlled)",
    "X": "Schedule X (prescription only, strictly controlled)",
    "Rx": "Prescription only (Rx)",
}


def _join(items: List[str]) -> str:
    items = [str(i) for i in items if i]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def _advice(result: dict) -> List[dict]:
    """Plain next steps. Each item: {"kind": ..., "text": ...}.

    kinds: stop (don't take it), prescription, caution, check, photo, pharmacist
    """
    out: List[dict] = []
    status = result.get("expiry_status")
    if status == "expired":
        out.append({"kind": "stop", "text": "It's past its expiry date. Don't take it. "
                    "Hand it in at a pharmacy for safe disposal and get a fresh pack."})
    elif status == "expiring_soon":
        out.append({"kind": "caution", "text": "It expires soon. Fine to use until the date "
                    "on the strip, then replace it."})
    elif status in (None, "unknown"):
        out.append({"kind": "photo", "text": "We couldn't read the expiry date. Look for "
                    "\"EXP\" on the edge of the strip or the box, and don't take it if you "
                    "can't find one."})

    found_by = result.get("identified_from")
    rx = result.get("requires_prescription")
    if found_by == "none":
        out.append({"kind": "photo", "text": "We couldn't read the ingredients. Take a photo "
                    "of the back of the strip, where it says \"Each tablet contains\", in good "
                    "light."})
        out.append({"kind": "pharmacist", "text": "Until then, don't take it unless you know "
                    "what it is. Any pharmacist can tell you from the strip in a minute."})
        return out

    if rx:
        schedule = result.get("schedule")
        label = f" The strip is marked {SCHEDULE_TEXT[schedule]}." if schedule in SCHEDULE_TEXT else ""
        out.append({"kind": "prescription", "text": "This is a prescription medicine." + label +
                    " Take it only if a doctor prescribed it for you, at the dose they gave. "
                    "If it was prescribed for someone else, don't take it."})
    for c in result.get("cautions") or []:
        out.append({"kind": "caution", "text": c})
    if found_by == "label":
        out.append({"kind": "pharmacist", "text": "We identified this from the ingredients on "
                    "the label, not from our full safety database. Show the strip to a "
                    "pharmacist to confirm it's right for you, especially if you take other "
                    "medicines."})
    elif status != "expired":
        out.append({"kind": "check", "text": "Run a safety check with your age and any other "
                    "medicines you take, or check it against your symptoms."})
    return out


def analyze_label_text(text: str, reference_date: Optional[date] = None) -> dict:
    """Resolve the medicine named on a label, parse its expiry, and say what
    to do next.

    match_method:
      "ingredient_name"    a generic in the main knowledge base is printed on the label
      "brand_name"         only a known brand is found
      "label_ingredients"  not in the main knowledge base; ingredients read from the label
      "none"               nothing identified
    """
    text = text or ""
    kb = get_kb()
    matches = kb.find_in_text(text)
    best = matches[0] if matches else None
    label = read_label(text)
    if best is None:
        # The label reader also knows other spellings and salt names
        # ("Amoxycillin Trihydrate"): use the full database entry if there is one.
        for hit in label.ingredients:
            m = kb.resolve(hit.entry.name)
            if m is not None:
                best, matches = m, [m]
                break

    # Every active ingredient named on the label, including all ingredients of
    # a combination brand ("Combiflam" -> ibuprofen + paracetamol).
    ingredients: list = []
    for m in matches:
        for ing in m.all_ingredients:
            if ing not in ingredients:
                ingredients.append(ing)
    for hit in label.ingredients:
        if not {hit.entry.name, *hit.entry.aliases} & set(ingredients):
            ingredients.append(hit.entry.name)

    # What each ingredient is, with the strength printed on the label
    details = []
    strengths = {h.entry.name: h.strength for h in label.ingredients}
    for ing in ingredients:
        entry = lookup(ing)
        d = entry.to_dict() if entry else {"name": ing, "class": None, "uses": [],
                                           "prescription_only": None, "caution": None}
        d["strength"] = strengths.get(ing)
        d["in_database"] = kb.get(ing) is not None
        details.append(d)

    if best:
        method = {"brand": "brand_name", "combination": "brand_name"}.get(best.kind, "ingredient_name")
        identified_from = "database"
        name = best.medicine.name.title()
    elif label.ingredients:
        method, identified_from = "label_ingredients", "label"
        name = " + ".join(h.entry.name.title() for h in label.ingredients[:3])
    else:
        method, identified_from, name = "none", "none", None

    result = {
        "medicine_name": name,
        "matched_ingredient": best.medicine.name if best else (label.ingredients[0].entry.name if label.ingredients else None),
        "matched_text": best.matched_text if best else (label.ingredients[0].matched_text if label.ingredients else None),
        "match_method": method,
        "identified_from": identified_from,
        "recognized": best is not None,
        "identified": identified_from != "none",
        "ingredients": ingredients,
        "ingredient_details": details,
        "other_ingredients_found": [i for i in ingredients if not best or i != best.medicine.name],
        "schedule": label.schedule,
        "label_mentions": label.mentions,
    }
    result.update(parse_expiry(text, reference_date))

    info = best.medicine.to_dict() if best else {}
    for key in ("treats", "side_effects", "warnings", "interactions"):
        result[key] = info.get(key, [])
    result["min_age"] = info.get("min_age")

    # Prescription status: printed on the label, in the database, or in the index
    rx_known = [d["prescription_only"] for d in details if d["prescription_only"] is not None]
    if best:
        rx = bool(info.get("requires_prescription")) or label.prescription_only
    elif label.ingredients:
        rx = label.prescription_only or any(rx_known)
    else:
        rx = True if label.prescription_only else None
    result["requires_prescription"] = rx
    result["prescription_only"] = rx

    # What it's for, and one sentence that says so
    if best:
        uses = list(info.get("treats", []))
        result["drug_class"] = None
        result["summary"] = None
    elif label.ingredients:
        uses = []
        for d in details:
            for u in d["uses"]:
                if u not in uses:
                    uses.append(u)
        for m in label.mentions:
            if not any(m in u for u in uses):
                uses.append(m)
        entries = [h.entry for h in label.ingredients]
        result["drug_class"] = entries[0].drug_class if len(entries) == 1 else None
        if len(entries) == 1:
            # Prescription status has its own badge and advice line
            result["summary"] = describe(entries[0], with_status=False)
        else:
            result["summary"] = (f"A combination of {_join([e.name for e in entries])}, usually "
                                 f"used for {_join(uses[:4])}.")
    else:
        uses = list(label.mentions)
        result["drug_class"] = None
        result["summary"] = (f"The label mentions {_join(uses)}, but we couldn't read the "
                             "ingredients." if uses else None)
    result["likely_uses"] = uses
    result["cautions"] = [] if best else list(dict.fromkeys(
        d["caution"] for d in details if d.get("caution")))
    result["advice"] = _advice(result)
    return result

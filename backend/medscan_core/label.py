"""
Identify a medicine and its expiry from label text.

Works on any text read off a strip or box: OCR output from `ocr.py`, or text
an AI agent read from a photo with its own vision. Agents with vision should
send the text here rather than the image, since it is faster and cheaper.
"""

from __future__ import annotations

from datetime import date
from typing import Optional

from .expiry import parse_expiry
from .knowledge import get_kb


def analyze_label_text(text: str, reference_date: Optional[date] = None) -> dict:
    """Resolve the medicine named on a label and parse its expiry.

    match_method is "ingredient_name" when a generic/active ingredient is
    printed on the label (strongest evidence), "brand_name" when only a known
    brand is found, and "none" when nothing in the knowledge base matched.
    """
    kb = get_kb()
    matches = kb.find_in_text(text or "")
    best = matches[0] if matches else None

    # Every active ingredient named on the label, including all ingredients of
    # a combination brand ("Combiflam" -> ibuprofen + paracetamol).
    ingredients: list = []
    for m in matches:
        for ing in m.all_ingredients:
            if ing not in ingredients:
                ingredients.append(ing)
    method = "none"
    if best:
        method = {"brand": "brand_name", "combination": "brand_name"}.get(best.kind, "ingredient_name")
    result = {
        "medicine_name": best.medicine.name.title() if best else None,
        "matched_ingredient": best.medicine.name if best else None,
        "matched_text": best.matched_text if best else None,
        "match_method": method,
        "recognized": best is not None,
        "ingredients": ingredients,
        "other_ingredients_found": [i for i in ingredients if not best or i != best.medicine.name],
    }
    result.update(parse_expiry(text or "", reference_date))
    info = best.medicine.to_dict() if best else {}
    for key in ("treats", "side_effects", "warnings", "interactions"):
        result[key] = info.get(key, [])
    result["min_age"] = info.get("min_age")
    result["requires_prescription"] = info.get("requires_prescription")
    return result
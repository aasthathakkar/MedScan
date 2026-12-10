"""
Symptoms -> condition -> curated medicines.

The model (symptom_model.pkl, made by train_symptom_model.py) reads a
description in English or Hinglish and scores MedScan's supported conditions
(fever, acidity, loose motions, ...). Medicines then come from the curated
CONDITION_MEDICINES table, never from the model directly, so MedScan can only
suggest medicines it has reviewed. If the description is about something it
doesn't cover ("other", e.g. depression, chest pain, UTI) or the model isn't
confident, it suggests nothing and says to see a doctor.

Emergency symptoms (chest pain, trouble breathing, stroke signs, ...) are
caught by fixed rules in red_flags.py before the model runs, so they never
get a medicine suggestion.

Environment:
  MEDSCAN_MODEL_DIR   folder with symptom_model.pkl (default: backend/)
"""

from __future__ import annotations

import os
import pickle
import re
import threading
import warnings
from pathlib import Path
from typing import List, Optional

from . import red_flags
from .label_reader import describe, lookup
from .knowledge import get_kb
from .symptom_data import CONDITION_MEDICINES

DEFAULT_MODEL_DIR = Path(__file__).resolve().parent.parent
MODEL_FILE = "symptom_model.pkl"

# Top condition must reach this probability, else no suggestion (tuned on dev queries).
MIN_CONFIDENCE = 0.20
# A second or third condition is included only above this probability.
SECONDARY_CONFIDENCE = 0.25
# Below this certainty, answers are flagged low_signal so the UI/agent can hedge.
LOW_SIGNAL = 0.40
# A single symptom phrase (after splitting) must reach this to count as understood.
SEGMENT_MIN = 0.30
SEGMENT_SECONDARY = 0.20
# Fit multiplier by position in CONDITION_MEDICINES (usual first choice first).
FIRST_CHOICE = (1.0, 0.92, 0.85, 0.8)
# Prescription-only medicines: the person may have no doctor to ask.
RX_FACTOR = 0.6
# "Good fit" for a medicine the person has, at or above this fit.
GOOD_FIT = 0.55
# Combination products (e.g. ibuprofen + paracetamol): fine, but a single
# ingredient that covers the same symptoms is the gentler choice.
COMBO_FACTOR = 0.9
MAX_SUGGESTIONS = 5
MAX_HAVE = 10

_lock = threading.Lock()
_model = None


class SymptomModel:
    def __init__(self, model_dir: Optional[str] = None):
        d = Path(model_dir or os.environ.get("MEDSCAN_MODEL_DIR") or DEFAULT_MODEL_DIR)
        path = d / MODEL_FILE
        if not path.exists():
            raise FileNotFoundError(f"{MODEL_FILE} not found in {d}. Run `python train_symptom_model.py`.")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=UserWarning)
            with open(path, "rb") as fh:
                bundle = pickle.load(fh)
        self.pipeline = bundle["pipeline"]
        self.version = bundle.get("version")
        self.classes = [str(c) for c in self.pipeline.classes_]

    def conditions(self, text: str, top_k: int = 3) -> List[dict]:
        """Ranked conditions with probabilities."""
        if not text or not text.strip():
            return []
        proba = self.pipeline.predict_proba([text.lower()])[0]
        order = proba.argsort()[::-1][:top_k]
        return [{"condition": self.classes[i], "probability": round(float(proba[i]), 4)} for i in order]

    # -- analysis ------------------------------------------------------------

    def _read(self, phrase: str, min_top: float) -> Optional[dict]:
        ranked = self.conditions(phrase, top_k=len(self.classes))
        if not ranked:
            return None
        top = ranked[0]
        if top["condition"] == "other" or top["probability"] < min_top:
            return {"matched": False, "top": top}
        found = [top] + [c for c in ranked[1:3]
                         if c["condition"] != "other" and c["probability"] >= SEGMENT_SECONDARY]
        # How sure we are it's something MedScan covers. Two real readings
        # ("runny nose" = allergy or cold) split the probability; together
        # they are still what we understood.
        certainty = min(0.99, sum(c["probability"] for c in ranked
                                  if c["condition"] != "other" and c["probability"] >= 0.15))
        return {"matched": True, "found": found, "certainty": certainty}

    def _segment_conditions(self, segment: str, min_top: float) -> Optional[dict]:
        """Conditions for one symptom phrase, or None if it isn't recognised."""
        best = self._read(segment, min_top)
        cleaned = " ".join(w for w in re.findall(r"[a-z']+", segment.lower()) if w not in _FILLER)
        if cleaned and cleaned != segment.lower().strip():
            alt = self._read(cleaned, min_top)       # "body ache since yesterday" -> "body ache"
            if alt and (best is None or not best["matched"]
                        or (alt["matched"] and alt["certainty"] > best["certainty"])):
                best = alt
        words = cleaned.split()
        if 2 <= len(words) <= 4:
            # "fever headache cough": several symptoms with no comma. Only used
            # when every word is clearly a symptom on its own.
            singles = [self._read(w, 0.7) for w in words]
            if all(r and r["matched"] for r in singles):
                found = {}
                for r in singles:
                    c = r["found"][0]
                    found[c["condition"]] = max(found.get(c["condition"], 0), c["probability"])
                if len(found) > 1:
                    return {"matched": True,
                            "found": [{"condition": c, "probability": p} for c, p in found.items()],
                            "certainty": sum(r["certainty"] for r in singles) / len(singles)}
        return best

    def analyze(self, text: str, top_k: int = 3, have: Optional[List[str]] = None,
                age: Optional[int] = None) -> dict:
        """Read the symptoms and score medicines for them, or abstain.

        The text is split into symptom phrases ("fever, headache and body
        ache" -> 3) and each is read on its own. Every suggested medicine gets
        a `fit` score (0-1) for THESE symptoms:

            fit = certainty x first_choice x prescription x (0.6 + 0.4 x coverage)

          certainty     how clearly we understood the symptoms (model probability)
          first_choice  1.0 for the usual first choice, lower for alternatives
          prescription  0.6 if it needs a prescription (no doctor to ask)
          coverage      share of the person's symptoms it helps with
          (x 0.9 for combination products: one ingredient is usually enough)

        So paracetamol for "fever" alone is ~95%, not 19%. `have` is a list of
        medicines the person already has; each gets the same score plus a
        plain verdict in `your_medicines`.

        Some medicines are left out, with the reason in `excluded`: anything
        below its minimum age when `age` is given, and painkillers that
        irritate the stomach (NSAIDs) when the complaint is the stomach.

        reason is None when medicines are suggested, otherwise one of
        "empty", "urgent" (an emergency symptom: see `urgent`),
        "out_of_scope" or "low_confidence".
        """
        empty = {"conditions": [], "matches": [], "your_medicines": [], "unmatched": [],
                 "notes": [], "excluded": [], "certainty": 0.0}
        flag = red_flags.check(text)
        if flag:
            return {**empty, "abstained": True, "reason": "urgent",
                    "urgent": {"flag": flag.flag, "message": flag.message}}
        if not text or not text.strip():
            return {**empty, "abstained": True, "reason": "empty"}

        segments = split_symptoms(text)
        read = []
        if len(segments) > 1:
            read = [(seg, self._segment_conditions(seg, SEGMENT_MIN)) for seg in segments]
        matched = [r for _, r in read if r and r["matched"]]
        unmatched = [seg for seg, r in read if r and not r["matched"]]

        if not matched:
            # One phrase, or none of the phrases was clear: read the whole text.
            whole = self._segment_conditions(text, MIN_CONFIDENCE)
            ranked = self.conditions(text, top_k=3)
            if whole is None:
                return {**empty, "abstained": True, "reason": "empty"}
            if not whole["matched"]:
                reason = "out_of_scope" if whole["top"]["condition"] == "other" else "low_confidence"
                return {**empty, "conditions": ranked, "abstained": True, "reason": reason}
            matched, unmatched = [whole], []

        # Conditions understood, strongest reading of each
        found: dict = {}
        for r in matched:
            for c in r["found"]:
                found[c["condition"]] = max(found.get(c["condition"], 0.0), c["probability"])
        conditions = [{"condition": c, "probability": round(p, 4)}
                      for c, p in sorted(found.items(), key=lambda kv: -kv[1])]
        certainty = sum(r["certainty"] for r in matched) / len(matched)
        n_symptoms = len(found) + len(unmatched)

        kb = get_kb()

        def score(ingredients) -> Optional[dict]:
            covers, best_rank = [], None
            for c in found:
                listed = CONDITION_MEDICINES.get(c, [])
                ranks = [listed.index(i) for i in ingredients if i in listed]
                if ranks:
                    covers.append(c)
                    r = min(ranks)
                    best_rank = r if best_rank is None else min(best_rank, r)
            if not covers:
                return None
            meds = [kb.get(i) for i in ingredients]
            rx = any(m is not None and m.requires_prescription for m in meds)
            coverage = len(covers) / n_symptoms
            first_choice = FIRST_CHOICE[min(best_rank, len(FIRST_CHOICE) - 1)]
            combo = len(set(ingredients)) > 1
            fit = (certainty * first_choice * (RX_FACTOR if rx else 1.0) * (0.6 + 0.4 * coverage)
                   * (COMBO_FACTOR if combo else 1.0))
            covers.sort(key=lambda c: -found[c])
            return {
                "fit": round(min(fit, 0.99), 4),
                "covers": covers,
                "misses": [c for c in found if c not in covers] + unmatched,
                "requires_prescription": rx,
            }

        stomach = "acidity" in found or bool(_STOMACH_RE.search(text))

        def unsuitable(ingredients) -> Optional[str]:
            """Why these ingredients shouldn't be taken here, or None."""
            for i in ingredients:
                med = kb.get(i)
                if age is not None and med is not None and med.min_age and age < med.min_age:
                    return f"Not for anyone under {med.min_age}."
                if stomach and i in STOMACH_IRRITANTS:
                    return "Can irritate the stomach, so it's not advised for stomach pain or acidity."
            return None

        # Every curated medicine for the understood conditions, scored
        scored, excluded = {}, []
        for c in found:
            for name in CONDITION_MEDICINES.get(c, []):
                if name in scored or any(e["medicine"] == name for e in excluded):
                    continue
                why = unsuitable((name,))
                if why:
                    excluded.append({"medicine": name, "reason": why})
                    continue
                sc = score((name,))
                if sc:
                    scored[name] = sc
        by_fit = sorted(scored, key=lambda n: -scored[n]["fit"])
        # Make sure each symptom gets its best medicine, then fill by fit
        chosen: List[str] = []
        for c in found:
            best = next((n for n in by_fit if c in scored[n]["covers"]), None)
            if best and best not in chosen:
                chosen.append(best)
        limit = min(max(top_k, len(chosen)), MAX_SUGGESTIONS)
        for n in by_fit:
            if len(chosen) >= limit:
                break
            if n not in chosen:
                chosen.append(n)
        chosen = sorted(chosen[:limit], key=lambda n: -scored[n]["fit"])

        matches = []
        for name in chosen:
            sc = scored[name]
            med = kb.get(name)
            info = med.to_dict() if med else {}
            matches.append({
                "medicine": name,
                "confidence": sc["fit"],
                "fit": sc["fit"],
                "covers": sc["covers"],
                "misses": sc["misses"],
                "for_condition": sc["covers"][0],
                "for_conditions": sc["covers"],
                "low_signal": certainty < LOW_SIGNAL,
                "treats": info.get("treats", []),
                "side_effects": info.get("side_effects", []),
                "warnings": info.get("warnings", []),
                "min_age": info.get("min_age"),
                "requires_prescription": sc["requires_prescription"],
            })

        yours, notes = self._your_medicines(have or [], found, score, unsuitable)
        if unmatched:
            notes.insert(0, "MedScan couldn't match " + _join([f"\u201c{u}\u201d" for u in unmatched])
                         + ". If it doesn't settle, please ask a doctor or pharmacist about it.")
        if not matches and not yours:
            # Everything that would fit was ruled out (age / stomach)
            return {**empty, "conditions": conditions, "excluded": excluded, "unmatched": unmatched,
                    "certainty": round(certainty, 4), "abstained": True, "reason": "none_suitable"}
        return {"conditions": conditions, "matches": matches, "your_medicines": yours,
                "unmatched": unmatched, "notes": notes, "excluded": excluded,
                "certainty": round(certainty, 4), "abstained": False, "reason": None}

    def _your_medicines(self, have: List[str], found: dict, score, unsuitable) -> tuple:
        """Verdict for each medicine the person already has."""
        kb = get_kb()
        out, seen, contains = [], set(), {}
        for raw in have[:MAX_HAVE]:
            name = (raw or "").strip()
            if not name or name.lower() in seen:
                continue
            seen.add(name.lower())
            match = kb.resolve(name)
            if match is None:
                entry = lookup(name)
                if entry:
                    # In the ingredient index: say what it is, but don't score it
                    msg = describe(entry)
                    msg += (" MedScan can't match it to your symptoms."
                            + (" It's a prescription medicine: take it only if a doctor "
                               "prescribed it for you." if entry.prescription_only else
                               " Ask a pharmacist if it suits your symptoms."))
                    out.append({"name": name, "known": False, "verdict": "unknown", "fit": 0.0,
                                "ingredients": [entry.name], "covers": [], "misses": list(found),
                                "requires_prescription": entry.prescription_only,
                                "likely_uses": list(entry.uses), "drug_class": entry.drug_class,
                                "message": msg})
                    continue
                out.append({"name": name, "known": False, "verdict": "unknown", "fit": 0.0,
                            "ingredients": [], "covers": [], "misses": list(found),
                            "message": f"MedScan doesn't know \u201c{name}\u201d yet. Type the "
                                       "ingredient printed on the strip (for example "
                                       "\u201cflunarizine\u201d) instead of the brand, or ask a "
                                       "pharmacist."})
                continue
            ingredients = list(match.all_ingredients)
            for i in ingredients:
                contains.setdefault(i, []).append(name)
            meds = [kb.get(i) for i in ingredients]
            warnings_ = [w for m in meds if m for w in m.warnings][:4]
            min_age = max((m.min_age for m in meds if m and m.min_age), default=None)
            sc = score(ingredients)
            why = unsuitable(ingredients)
            if why:
                out.append({"name": name, "known": True, "verdict": "avoid", "fit": 0.0,
                            "ingredients": ingredients, "covers": sc["covers"] if sc else [],
                            "misses": list(found),
                            "requires_prescription": any(m and m.requires_prescription for m in meds),
                            "warnings": warnings_, "min_age": min_age,
                            "message": f"Better not to take it now. {why}"})
                continue
            if sc is None:
                uses = [t for m in meds if m for t in m.treats][:3]
                out.append({"name": name, "known": True, "verdict": "not_for_this", "fit": 0.0,
                            "ingredients": ingredients, "covers": [], "misses": list(found),
                            "requires_prescription": any(m and m.requires_prescription for m in meds),
                            "warnings": warnings_, "min_age": min_age,
                            "message": f"Not usually used for {_join([label(c) for c in found])}."
                                       + (f" It's for {_join(uses)}." if uses else "")})
                continue
            verdict = "good_fit" if sc["fit"] >= GOOD_FIT else "partial"
            msg = f"Commonly used for {_join([label(c) for c in sc['covers']])}."
            if len(set(ingredients)) > 1:
                single = [i for i in ingredients if (score((i,)) or {}).get("covers") == sc["covers"]]
                if single:
                    msg += (f" It has {len(set(ingredients))} medicines in one; plain {single[0]} "
                            "alone is usually enough and gentler.")
            if sc["misses"]:
                msg += f" It won't help with {_join([label(c) if c in found else c for c in sc['misses']])}."
            if sc["requires_prescription"]:
                msg += " Needs a prescription: take it only if a doctor prescribed it for you."
            out.append({"name": name, "known": True, "verdict": verdict, **sc,
                        "ingredients": ingredients, "warnings": warnings_, "min_age": min_age,
                        "message": msg})
        out.sort(key=lambda m: -m["fit"])
        notes = []
        for ingredient, names in contains.items():
            if len(names) > 1:
                notes.append(f"{_join(names)} all contain {ingredient}. Take only one of them, "
                             "or you may take too much." if len(names) > 2 else
                             f"{names[0]} and {names[1]} both contain {ingredient}. "
                             "Take only one of them, or you may take too much.")
        return out, notes


# Condition ids -> the words people use
CONDITION_LABELS = {"diarrhea": "loose motions", "pain": "pain", "cold": "cold",
                    "dehydration": "dehydration", "hypertension": "high blood pressure"}


def label(condition: str) -> str:
    return CONDITION_LABELS.get(condition, condition.replace("_", " "))


def _join(items: List[str]) -> str:
    items = [str(i) for i in items]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


# Painkillers that irritate the stomach (NSAIDs)
STOMACH_IRRITANTS = {"ibuprofen", "diclofenac", "aspirin", "naproxen", "mefenamic acid"}
_STOMACH_RE = re.compile(r"\b(stomach|abdomen|abdominal|tummy|belly|pet|ulcer|gastric|acidity|acid reflux)\b", re.I)

# Words that separate symptoms: commas, "and", Hinglish "aur", ...
_SPLIT_RE = re.compile(r"\s*(?:[,;/\n+&]|\band\b|\baur\b|\bor\b|\bwith\b|\bplus\b|"
                       r"\balso\b|\bbut\b|\bthen\b|\bsath\b|\bsaath\b|\bbhi\b)\s*", re.I)
# Phrases that carry no symptom ("since yesterday", "mujhe", "2 days")
_FILLER = set("""i im i'm me my have has had having got am is are was feel feeling felt a an the some
since from for till until yesterday today tonight morning evening night day days week weeks hours hour
last past few couple of very bit little lot slightly mild bad really since kal aaj se ho raha rahi rahe
hai hain tha thi mujhe mera meri mere bahut thoda din raat subah sham""".split())


def split_symptoms(text: str) -> List[str]:
    """'Fever, headache and body ache since yesterday' -> ['fever', 'headache', 'body ache since yesterday']"""
    parts = [p.strip(" .!?-") for p in _SPLIT_RE.split(text or "")]
    out = []
    for p in parts:
        words = re.findall(r"[a-z']+", p.lower())
        if words and any(w not in _FILLER for w in words):
            out.append(p)
    return out


def get_model() -> SymptomModel:
    global _model
    with _lock:
        if _model is None:
            _model = SymptomModel()
    return _model


def suggest(text: str, top_k: int = 3) -> List[dict]:
    """Medicines commonly used for the described symptoms ([] = see a doctor)."""
    return get_model().analyze(text, top_k=top_k)["matches"]
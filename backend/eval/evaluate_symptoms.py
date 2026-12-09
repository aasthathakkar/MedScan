"""
Score symptom models on realistic queries (eval/symptom_queries.csv).

    python eval/evaluate_symptoms.py

A query counts as answered well when:
  - in scope: one of the top 3 suggested medicines is right for one of its
    labelled conditions (CONDITION_MEDICINES), and
  - out of scope ("other": depression, chest pain, UTI, ...): nothing is
    suggested, because the right answer is "see a doctor".

Queries are split into dev (used to choose settings) and test (reported) by a
hash of the text, so the split never changes. Compares against the legacy
model (model.pkl + tfidf.pkl) when those files exist.
"""

import hashlib
import pickle
import sys
import warnings
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent
sys.path.insert(0, str(BACKEND))

from medscan_core.knowledge import get_kb  # noqa: E402
from medscan_core.symptom_data import CONDITION_MEDICINES  # noqa: E402
from medscan_core.symptoms import SymptomModel  # noqa: E402


def load_queries() -> pd.DataFrame:
    q = pd.read_csv(HERE / "symptom_queries.csv")
    q["labels"] = q["conditions"].str.split("|")
    q["split"] = q["query"].map(
        lambda s: "dev" if int(hashlib.md5(s.encode()).hexdigest(), 16) % 2 == 0 else "test")
    return q


def score(queries: pd.DataFrame, suggest) -> dict:
    """suggest(text) -> list of generic medicine names ([] = no suggestion)."""
    in_scope_hits, in_scope_n, oos_hits, oos_n = 0, 0, 0, 0
    misses = []
    for text, labels in zip(queries["query"], queries["labels"]):
        meds = suggest(text)
        if labels == ["other"]:
            oos_n += 1
            ok = not meds
            oos_hits += ok
        else:
            in_scope_n += 1
            allowed = {m for c in labels for m in CONDITION_MEDICINES.get(c, [])}
            ok = bool(set(meds[:3]) & allowed)
            in_scope_hits += ok
        if not ok:
            misses.append((text, labels, meds[:3]))
    return {
        "overall": (in_scope_hits + oos_hits) / max(1, in_scope_n + oos_n),
        "in_scope": in_scope_hits / max(1, in_scope_n),
        "out_of_scope": oos_hits / max(1, oos_n),
        "misses": misses,
    }


def legacy_suggester():
    """The original model as the web app used it: top 3 drugs with >= 8% confidence."""
    model_path, tfidf_path = BACKEND / "model.pkl", BACKEND / "tfidf.pkl"
    if not (model_path.exists() and tfidf_path.exists()):
        return None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        clf = pickle.load(open(model_path, "rb"))
        vec = pickle.load(open(tfidf_path, "rb"))
    kb = get_kb()

    def suggest(text):
        p = clf.predict_proba(vec.transform([text.lower()]))[0]
        out = []
        for i in p.argsort()[::-1][:3]:
            if p[i] >= 0.08:
                m = kb.resolve(str(clf.classes_[i]))
                out.append(m.medicine.name if m else f"?{clf.classes_[i]}")
        return out
    return suggest


def main():
    q = load_queries()
    model = SymptomModel()
    models = {"symptom model v2": lambda t: [m["medicine"] for m in model.analyze(t)["matches"]]}
    legacy = legacy_suggester()
    if legacy:
        models = {"legacy (model.pkl)": legacy, **models}
    print(f"{len(q)} queries: {(q.split == 'dev').sum()} dev, {(q.split == 'test').sum()} test\n")
    print(f"{'model':20} {'split':5} {'overall':>8} {'in-scope':>9} {'out-of-scope':>13}")
    for name, fn in models.items():
        for split in ("dev", "test"):
            r = score(q[q.split == split], fn)
            print(f"{name:20} {split:5} {r['overall']:8.0%} {r['in_scope']:9.0%} {r['out_of_scope']:13.0%}")
    r = score(q[q.split == "test"], models["symptom model v2"])
    if r["misses"]:
        print("\nv2 misses on test:")
        for text, labels, meds in r["misses"]:
            print(f"  {text!r:45} expected {labels}, got {meds or 'no suggestion'}")


if __name__ == "__main__":
    main()
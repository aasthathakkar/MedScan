"""
Train the symptom model: symptom description -> condition.

    python train_symptom_model.py            # writes symptom_model.pkl (seconds)

Trains only on MedScan's own phrases (medscan_core/symptom_data.py), so it
needs no external dataset and carries no third-party licence terms. Evaluate
with `python eval/evaluate_symptoms.py`.

Why not the WebMD reviews? The old model (train_model.py) predicted which drug
a WebMD reviewer took from the review's condition label. Its 29.5% top-1 /
61.0% top-3 was already the ceiling for that set-up (30.6% / 61.6%), users
don't type WebMD labels, and the scraped reviews have no licence for
commercial use. Adding the reviews to this model did not help on realistic
queries either (see eval/README.md).
"""

import pickle
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline, make_union

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from medscan_core.symptom_data import CONDITIONS, PHRASES  # noqa: E402

MODEL_PATH = HERE / "symptom_model.pkl"
MODEL_VERSION = 2
C = 10.0  # chosen on the dev half of eval/symptom_queries.csv


def training_frame() -> pd.DataFrame:
    rows = [(p.lower(), cond) for cond, phrases in PHRASES.items() for p in phrases]
    return pd.DataFrame(rows, columns=["text", "label"])


def build_pipeline():
    features = make_union(
        TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True),
        # Character n-grams make it robust to typos and spelling variants
        # ("diarrhoea", "loose motons", "khaansi").
        TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True),
    )
    return make_pipeline(features, LogisticRegression(C=C, max_iter=3000, class_weight="balanced"))


def train(path: Path = MODEL_PATH) -> dict:
    df = training_frame()
    missing = set(CONDITIONS) - set(df["label"])
    if missing:
        raise ValueError(f"No phrases for conditions: {sorted(missing)}")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        pipeline = build_pipeline().fit(df["text"], df["label"])
    bundle = {
        "version": MODEL_VERSION,
        "pipeline": pipeline,
        "conditions": list(pipeline.classes_),
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "n_phrases": len(df),
    }
    with open(path, "wb") as fh:
        pickle.dump(bundle, fh)
    print(f"Saved {path.name}: {len(df)} phrases, {len(bundle['conditions'])} conditions")
    return bundle


if __name__ == "__main__":
    train()
import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

import fasttext
import numpy as np
from catboost import CatBoostClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score, brier_score_loss, confusion_matrix, f1_score,
    precision_recall_curve, precision_score, recall_score, roc_auc_score,
)
from sklearn.pipeline import make_pipeline

from .classifier import encode_texts
from .config import MODELS_DIR
from .preprocess import PREPROCESS_VERSION
from .training_data import load_emails, temporal_splits

SEED = 42


def measure(y: np.ndarray, scores: np.ndarray, threshold: float) -> dict:
    predicted = scores >= threshold
    tn, fp, fn, tp = [int(value) for value in confusion_matrix(y, predicted, labels=[0, 1]).ravel()]
    return {
        "roc_auc": float(roc_auc_score(y, scores)),
        "average_precision": float(average_precision_score(y, scores)),
        "brier": float(brier_score_loss(y, scores)),
        "precision": float(precision_score(y, predicted, zero_division=0)),
        "recall": float(recall_score(y, predicted)),
        "f1": float(f1_score(y, predicted)),
        "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
    }


def assess(predict, text: dict, labels: dict) -> tuple[LogisticRegression, float, dict]:
    calibrator = LogisticRegression(C=100, random_state=SEED)
    calibrator.fit(predict(text["calibration"]).reshape(-1, 1), labels["calibration"])
    valid = calibrator.predict_proba(predict(text["validation"]).reshape(-1, 1))[:, 1]
    precision, recall, thresholds = precision_recall_curve(labels["validation"], valid)
    p, r = precision[:-1], recall[:-1]
    f1 = np.divide(2 * p * r, p + r, out=np.zeros_like(p), where=p + r > 0)
    best = max(range(len(thresholds)), key=lambda index: (f1[index], r[index]))
    threshold = float(thresholds[best])
    test = calibrator.predict_proba(predict(text["test"]).reshape(-1, 1))[:, 1]
    return calibrator, threshold, {
        "threshold": threshold,
        "validation": measure(labels["validation"], valid, threshold),
        "test": measure(labels["test"], test, threshold),
    }


def save_bundle(
    role_path: Path, encoder, classifier: CatBoostClassifier, calibrator: LogisticRegression, threshold: float,
) -> None:
    role_path.mkdir(parents=True, exist_ok=True)
    artifact = Path(tempfile.mkdtemp(prefix="run-", dir=role_path))
    try:
        encoder.save_model(str(artifact / "fasttext.bin"))
        classifier.save_model(str(artifact / "catboost.cbm"))
        metadata = {
            "format": 1,
            "artifact_dir": artifact.name,
            "preprocess": PREPROCESS_VERSION,
            "threshold": threshold,
            "calibrator_coef": float(calibrator.coef_[0, 0]),
            "calibrator_intercept": float(calibrator.intercept_[0]),
        }
        with tempfile.TemporaryDirectory(prefix=".manifest-", dir=role_path) as directory:
            staged = Path(directory) / "model.json"
            staged.write_text(json.dumps(metadata, indent=2, allow_nan=False) + "\n", encoding="utf-8")
            staged.replace(role_path / staged.name)
    except Exception:
        shutil.rmtree(artifact)
        raise


def train(source: Path, models_dir: Path, role: str, report_path: Path, synthetic: bool = False) -> dict:
    folds, split_summary = temporal_splits(load_emails(source))
    text = {key: value["text"].tolist() for key, value in folds.items()}
    labels = {key: value["label"].to_numpy() for key, value in folds.items()}

    baseline = make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True),
        LogisticRegression(class_weight="balanced", max_iter=1500, random_state=SEED),
    )
    baseline.fit(text["train"], labels["train"])
    _, _, baseline_results = assess(lambda inputs: baseline.predict_proba(inputs)[:, 1], text, labels)

    with tempfile.TemporaryDirectory(prefix="mail-training-") as directory:
        corpus = Path(directory) / "train.txt"
        corpus.write_text("\n".join(text["train"]) + "\n", encoding="utf-8")
        encoder = fasttext.train_unsupervised(
            str(corpus), model="skipgram", dim=64, epoch=15, minCount=2, bucket=20_000,
            minn=3, maxn=5, thread=1, verbose=0,
        )
    classifier = CatBoostClassifier(
        iterations=400, depth=5, learning_rate=0.05, auto_class_weights="Balanced",
        random_seed=SEED, thread_count=2, verbose=False, allow_writing_files=False,
    )
    classifier.fit(encode_texts(text["train"], encoder), labels["train"])
    calibrator, threshold, fasttext_results = assess(
        lambda inputs: classifier.predict_proba(encode_texts(inputs, encoder))[:, 1], text, labels,
    )
    save_bundle(models_dir / role, encoder, classifier, calibrator, threshold)

    report = {
        "dataset": "synthetic_smoke" if synthetic else "local_csv",
        "role": role,
        "preprocess": PREPROCESS_VERSION,
        "split": split_summary,
        "results": {"tfidf_logistic": baseline_results, "fasttext_catboost": fasttext_results},
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Обучение классификатора важности писем")
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--models-dir", type=Path, default=MODELS_DIR)
    parser.add_argument("--role", choices=["student", "teacher"], default="student")
    parser.add_argument("--report", type=Path, default=Path("results/metrics.json"))
    parser.add_argument("--synthetic", action="store_true", help="пометить учебный прогон на вымышленных письмах")
    args = parser.parse_args()
    train(args.data, args.models_dir, args.role, args.report, args.synthetic)
    print(f"Модель сохранена в {args.models_dir / args.role}, метрики в {args.report}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        sys.exit(str(error))

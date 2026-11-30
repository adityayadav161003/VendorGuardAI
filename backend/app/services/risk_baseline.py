"""
Supervised Risk Baseline (scikit-learn) for Synthetic Supplier-Disjoint Evaluation.

Implements the documented baseline model described in Report §4.3 and Synopsis §17.2:
- Interpretable features: identity_discrepancies, expired_certs, bank_mismatch,
  shared_director_links, evidence_coverage, unreadable_doc_ratio.
- Evaluated on supplier-disjoint train/test splits of synthetic labelled profiles.
- Reports ROC-AUC, PR-AUC, Brier calibration score, and confusion matrix.

DISCLAIMER: Trained and evaluated solely on synthetic fixtures; not calibrated
for real-world fraud probability.
"""

from typing import Dict, Any, List, Tuple
import random

from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    roc_auc_score,
)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

FEATURE_NAMES = [
    "identity_discrepancies",
    "expired_certs",
    "bank_mismatch",
    "shared_director_links",
    "evidence_coverage",
    "unreadable_doc_ratio",
]


def _generate_synthetic_suppliers(seed: int = 42, n_per_class: int = 40) -> Tuple[List[List[float]], List[int]]:
    """Generates deterministic, supplier-disjoint synthetic feature vectors."""
    rng = random.Random(seed)
    X: List[List[float]] = []
    y: List[int] = []

    # Class 0: Low-risk / compliant suppliers
    for _ in range(n_per_class):
        X.append([
            0.0 if rng.random() < 0.88 else 1.0,
            0.0 if rng.random() < 0.90 else 1.0,
            0.0,
            0.0 if rng.random() < 0.85 else 1.0,
            round(rng.uniform(0.65, 1.0), 3),
            round(rng.uniform(0.0, 0.15), 3),
        ])
        y.append(0)

    # Class 1: High-risk / discrepant suppliers
    for _ in range(n_per_class):
        X.append([
            float(rng.choice([1, 2, 3])),
            float(rng.choice([0, 1, 2])),
            1.0 if rng.random() < 0.70 else 0.0,
            float(rng.choice([0, 1, 2, 3])),
            round(rng.uniform(0.25, 0.85), 3),
            round(rng.uniform(0.0, 0.50), 3),
        ])
        y.append(1)

    combined = list(zip(X, y))
    rng.shuffle(combined)
    X_shuf, y_shuf = zip(*combined)
    return list(X_shuf), list(y_shuf)


def evaluate_risk_baseline() -> Dict[str, Any]:
    """
    Trains and evaluates a LogisticRegression baseline on a 70/30 supplier-disjoint
    synthetic split. Returns ROC-AUC, PR-AUC, Brier score, and confusion matrix.
    """
    X, y = _generate_synthetic_suppliers(seed=42, n_per_class=40)
    split = int(len(X) * 0.7)
    X_train, X_test = X[:split], X[split:]
    y_train, y_test = y[:split], y[split:]

    clf = make_pipeline(StandardScaler(), LogisticRegression(random_state=42))
    clf.fit(X_train, y_train)

    probs = clf.predict_proba(X_test)[:, 1]
    preds = clf.predict(X_test)
    cm = confusion_matrix(y_test, preds, labels=[0, 1])

    return {
        "model": "LogisticRegression (StandardScaler)",
        "features": FEATURE_NAMES,
        "train_size": len(X_train),
        "test_size": len(X_test),
        "roc_auc": round(float(roc_auc_score(y_test, probs)), 3),
        "pr_auc": round(float(average_precision_score(y_test, probs)), 3),
        "brier_score": round(float(brier_score_loss(y_test, probs)), 3),
        "accuracy": round(sum(int(p == a) for p, a in zip(preds, y_test)) / len(y_test), 3),
        "confusion_matrix": {
            "tn": int(cm[0][0]),
            "fp": int(cm[0][1]),
            "fn": int(cm[1][0]),
            "tp": int(cm[1][1]),
        },
        "disclaimer": "Synthetic supplier-disjoint split only; not calibrated for real-world fraud probability.",
    }

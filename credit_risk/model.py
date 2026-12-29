"""Train two benchmark models, calibrate on a separate split, and score once."""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score, brier_score_loss, precision_score, recall_score,
    roc_auc_score, roc_curve,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from credit_risk.source import BILL_COLUMNS, PAYMENT_COLUMNS, REPAYMENT_COLUMNS

SEED = 42
REFERENCE_CUTOFF = 0.20
LGD = 0.45
CUTOFFS = (0.08, 0.10, 0.12, 0.15, 0.20, 0.25, 0.30, 0.40, 0.50)
COMPARATOR = "HistGradientBoosting"


@dataclass(frozen=True)
class ModelResult:
    scored: pd.DataFrame
    metrics: pd.DataFrame
    calibration: pd.DataFrame
    importance: pd.DataFrame
    splits: dict[str, int]


def features(data: pd.DataFrame) -> pd.DataFrame:
    result = data.loc[:, ["limit_bal", *REPAYMENT_COLUMNS]].copy()
    for month, (bill, payment) in enumerate(zip(BILL_COLUMNS, PAYMENT_COLUMNS, strict=True), 1):
        result[f"bill_to_limit_{month}"] = data[bill] / data["limit_bal"]
        result[f"payment_to_limit_{month}"] = data[payment] / data["limit_bal"]
    return result


def log_odds(probability: np.ndarray) -> np.ndarray:
    p = np.clip(probability, 1e-12, 1 - 1e-12)
    return np.log(p / (1 - p)).reshape(-1, 1)


def measure(y: pd.Series, probability: np.ndarray, limit: pd.Series) -> dict[str, float]:
    false_positive, true_positive, _ = roc_curve(y, probability)
    flagged = probability >= REFERENCE_CUTOFF
    return {
        "roc_auc": float(roc_auc_score(y, probability)),
        "average_precision": float(average_precision_score(y, probability)),
        "ks": float(np.max(true_positive - false_positive)),
        "brier": float(brier_score_loss(y, probability)),
        "mean_pd": float(np.mean(probability)),
        "observed_default_rate": float(y.mean()),
        "precision_at_20pct": float(precision_score(y, flagged, zero_division=0)),
        "recall_at_20pct": float(recall_score(y, flagged, zero_division=0)),
        "expected_loss_ntd": float(np.dot(probability, limit) * LGD),
    }


def train_and_score(data: pd.DataFrame) -> ModelResult:
    stratify = data["defaulted"]
    develop, test = train_test_split(data, test_size=0.25, stratify=stratify, random_state=SEED)
    train, calibration = train_test_split(
        develop, test_size=0.20, stratify=develop["defaulted"], random_state=SEED,
    )
    train_x, cal_x, test_x = (features(frame) for frame in (train, calibration, test))
    models = {
        "LogisticRegression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)),
        COMPARATOR: HistGradientBoostingClassifier(
            max_iter=150, max_depth=5, learning_rate=0.05, random_state=SEED,
            early_stopping=False,
        ),
    }
    scored = test.loc[:, [
        "id", "defaulted", "limit_bal", "repayment_band", "limit_band", "sex", "age",
    ]].copy()
    metrics = []
    reliability = []
    with threadpool_limits(limits=2):
        for name, model in models.items():
            model.fit(train_x, train["defaulted"])
            cal_pd = model.predict_proba(cal_x)[:, 1]
            sigmoid = LogisticRegression(alpha=1e-6, max_iter=1000)
            sigmoid.fit(log_odds(cal_pd), calibration["defaulted"])
            raw_pd = model.predict_proba(test_x)[:, 1]
            calibrated_pd = sigmoid.predict_proba(log_odds(raw_pd))[:, 1]
            if name == COMPARATOR:
                scored["pd"] = calibrated_pd
            for scale, probability in (("Uncalibrated", raw_pd), ("Calibrated", calibrated_pd)):
                metrics.append({
                    "model": name, "probability": scale,
                    **measure(test["defaulted"], probability, test["limit_bal"]),
                })
                observed, predicted = calibration_curve(
                    test["defaulted"], probability, n_bins=10, strategy="quantile",
                )
                reliability.extend(
                    {"model": name, "probability": scale, "bin": bin_number,
                     "mean_pd": x, "default_rate": y}
                    for bin_number, (x, y) in enumerate(zip(predicted, observed, strict=True), 1)
                )
        attribution = permutation_importance(
            models[COMPARATOR], test_x, test["defaulted"], scoring="roc_auc",
            n_repeats=5, random_state=SEED,
        )
    scored["risk_band"] = pd.cut(
        scored["pd"], bins=[0, 0.10, 0.25, 1], right=False,
        labels=["Below 10%", "10% to under 25%", "25% and above"],
    ).astype("string").fillna("25% and above")
    scored["expected_loss_ntd"] = scored["pd"] * scored["limit_bal"] * LGD
    importance = pd.DataFrame({
        "feature": test_x.columns, "mean_auc_decrease": attribution.importances_mean,
        "repeat_std": attribution.importances_std,
    }).sort_values("mean_auc_decrease", ascending=False)
    return ModelResult(scored, pd.DataFrame(metrics), pd.DataFrame(reliability), importance, {
        "training": len(train), "calibration": len(calibration), "holdout": len(test),
    })

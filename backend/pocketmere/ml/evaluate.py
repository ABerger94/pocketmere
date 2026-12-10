"""Evaluate a backend on the frozen held-out TDC test split (§8).

Reports metrics whatever they are (M2 exit gate). This is the ONLY module that
reads the test split, via `load_test(..., _caller="evaluate")`.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from sklearn.metrics import (
    average_precision_score,
    mean_absolute_error,
    r2_score,
    roc_auc_score,
    root_mean_squared_error,
)

from .base import ENDPOINTS, PropertyPredictor, split_hash
from .datasets import load_test


def evaluate_backend(predictor: PropertyPredictor, endpoint: str) -> dict[str, Any]:
    spec = ENDPOINTS[endpoint]
    test = load_test(endpoint, _caller="evaluate")

    y_true: list[float] = []
    y_pred: list[float] = []
    for smi, y in zip(test.smiles, test.y):
        try:
            p = predictor.predict(smi, endpoint)
        except Exception:
            continue  # unparseable SMILES: excluded, reported in coverage
        y_true.append(float(y))
        y_pred.append(float(p.value))

    n = len(y_true)
    out: dict[str, Any] = {
        "endpoint": endpoint,
        "task": spec.task,
        "backend": predictor.name,
        "backend_version": predictor.version,
        "n_test": len(test.smiles),
        "n_scored": n,
        "coverage": round(n / len(test.smiles), 4) if test.smiles else 0.0,
        "split": split_hash(endpoint),
    }
    if n == 0:
        out["error"] = "no scorable molecules"
        return out

    yt = np.array(y_true)
    yp = np.array(y_pred)
    if spec.task == "regression":
        out["metrics"] = {
            "mae": round(float(mean_absolute_error(yt, yp)), 4),
            "rmse": round(float(root_mean_squared_error(yt, yp)), 4),
            "r2": round(float(r2_score(yt, yp)), 4),
        }
    else:
        yt_int = yt.astype(int)
        metrics: dict[str, Any] = {}
        # ROC-AUC/PRAUC need both classes present in y_true.
        if len(set(yt_int.tolist())) > 1:
            metrics["roc_auc"] = round(float(roc_auc_score(yt_int, yp)), 4)
            metrics["pr_auc"] = round(float(average_precision_score(yt_int, yp)), 4)
        else:
            metrics["roc_auc"] = None
            metrics["pr_auc"] = None
            metrics["note"] = "only one class in test labels"
        out["metrics"] = metrics
    return out

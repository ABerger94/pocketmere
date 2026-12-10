"""Torch-free baseline backend: RDKit Morgan fingerprints + scikit-learn RF.

Always available (no torch), fast on CPU — the Tier-L-light fallback (DR-0005) and
a sanity check against Chemprop. Trains on the frozen TDC train split, carries its
training fingerprints for an applicability-domain flag, and reports uncertainty
from the per-tree spread.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor

from .. import config
from . import features
from .base import ENDPOINTS, Prediction, split_hash
from .datasets import load_training_data

BACKEND_NAME = "baseline-rf"
BACKEND_VERSION = "1.0"
N_ESTIMATORS = 200
_SEED = 1

# Applicability-domain thresholds on max-Tanimoto to the training set.
_IN_DOMAIN = 0.4
_NEAR_DOMAIN = 0.25


def _bundle_path(endpoint: str) -> Path:
    return config.models_dir() / f"baseline_{endpoint}.joblib"


def train_endpoint(endpoint: str) -> dict:
    """Train + persist a baseline model for one endpoint. Returns a small summary."""
    config.require_training_space()  # fail loudly if < 3 GB free (§4, DR-0007)
    spec = ENDPOINTS[endpoint]
    train, _valid = load_training_data(endpoint)  # test never touched (§8)
    X, _bvs, kept = features.featurize_many(train.smiles)
    y = np.array([train.y[i] for i in kept], dtype=float)

    if spec.task == "classification":
        model = RandomForestClassifier(n_estimators=N_ESTIMATORS, random_state=_SEED, n_jobs=-1)
        model.fit(X, y.astype(int))
    else:
        model = RandomForestRegressor(n_estimators=N_ESTIMATORS, random_state=_SEED, n_jobs=-1)
        model.fit(X, y)

    bundle = {
        "endpoint": endpoint,
        "task": spec.task,
        "unit": spec.unit,
        "model": model,
        "X_train": X.astype(np.uint8),  # for applicability domain (numpy Tanimoto)
        "backend": BACKEND_NAME,
        "version": BACKEND_VERSION,
        "split": split_hash(endpoint),
        "fp": {"radius": features.FP_RADIUS, "nbits": features.FP_NBITS},
        "n_train": int(X.shape[0]),
    }
    joblib.dump(bundle, _bundle_path(endpoint))
    return {"endpoint": endpoint, "n_train": int(X.shape[0]), "task": spec.task}


def _max_tanimoto_numpy(q: np.ndarray, X: np.ndarray) -> float:
    """Max Tanimoto of binary vector q against rows of binary matrix X (vectorized)."""
    if X.shape[0] == 0:
        return 0.0
    inter = X @ q
    union = X.sum(axis=1) + q.sum() - inter
    with np.errstate(divide="ignore", invalid="ignore"):
        tani = np.where(union > 0, inter / union, 0.0)
    return float(tani.max())


def _applicability(score: float) -> str:
    if score >= _IN_DOMAIN:
        return "in_domain"
    if score >= _NEAR_DOMAIN:
        return "near_domain"
    return "out_of_domain"


class BaselinePredictor:
    name = BACKEND_NAME
    version = BACKEND_VERSION

    def __init__(self) -> None:
        self._cache: dict[str, dict] = {}

    def endpoints(self) -> list[str]:
        return [e for e in ENDPOINTS if _bundle_path(e).exists()]

    def _load(self, endpoint: str) -> dict:
        if endpoint not in self._cache:
            p = _bundle_path(endpoint)
            if not p.exists():
                raise FileNotFoundError(
                    f"No trained baseline model for {endpoint!r}. Run "
                    f"`pocketmere train-admet` (or train_endpoint)."
                )
            self._cache[endpoint] = joblib.load(p)
        return self._cache[endpoint]

    def predict(self, smiles: str, endpoint: str) -> Prediction:
        b = self._load(endpoint)
        spec = ENDPOINTS[endpoint]
        _bv, arr = features.fingerprint(smiles)
        q = arr.astype(np.float64)
        X = q.reshape(1, -1)

        model = b["model"]
        if spec.task == "classification":
            # per-tree probability of class 1
            per_tree = np.array([t.predict_proba(X)[0] for t in model.estimators_])
            classes = list(model.classes_)
            idx1 = classes.index(1) if 1 in classes else (len(classes) - 1)
            probs = per_tree[:, idx1]
            value = float(probs.mean())
            unc = float(probs.std())
        else:
            per_tree = np.array([t.predict(X)[0] for t in model.estimators_])
            value = float(per_tree.mean())
            unc = float(per_tree.std())

        score = _max_tanimoto_numpy(q.astype(np.uint8), b["X_train"])
        return Prediction(
            endpoint=endpoint,
            value=round(value, 4),
            unit=spec.unit,
            model_name=f"{BACKEND_NAME} (RF/{N_ESTIMATORS}, ECFP{2*features.FP_RADIUS})",
            model_version=BACKEND_VERSION,
            training_data=b["split"],
            uncertainty=round(unc, 4),
            uncertainty_kind="tree_variance",
            applicability=_applicability(score),
            applicability_score=round(score, 3),
        )

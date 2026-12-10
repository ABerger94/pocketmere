"""Chemprop (D-MPNN) backend behind the shared PropertyPredictor interface.

Alek's rulings (M2): framework is "both, Chemprop first"; ensemble size N=5;
baseline-only fallback is acceptable. This module trains a 5-member D-MPNN
ensemble per endpoint on the frozen TDC train/valid splits, reports the
ensemble mean as the value and the ensemble standard deviation as the
uncertainty (``uncertainty_kind="ensemble_std"``), and carries the training
fingerprints for the same Tanimoto applicability-domain flag the baseline uses.

Heavy imports (torch, chemprop, lightning) happen inside functions so that
importing this module — and the registry that references it — never drags torch
in for callers that only want the baseline backend (design doc §4 RAM rule,
DR-0005). On the ASUS the CPU training time is Alek's to witness; the cloud run
only proves the pipeline trains, persists, predicts and evaluates with every
number labelled.
"""

from __future__ import annotations

import json
import warnings
from pathlib import Path

import numpy as np

from .. import config
from . import features
from .base import ENDPOINTS, Prediction, split_hash
from .datasets import load_training_data

BACKEND_NAME = "chemprop-dmpnn"
BACKEND_VERSION = "1.0"

# Ensemble size (Alek's ruling: N=5).
N_MEMBERS = 5

# Modest CPU-friendly architecture/budget. Early stopping on the frozen valid
# split keeps wall-clock bounded without ever touching the test split (§8).
_D_H = 300
_DEPTH = 3
_MAX_EPOCHS = 50
_PATIENCE = 10
_BATCH_SIZE = 64

# Applicability-domain thresholds on max-Tanimoto to the training set
# (identical to the baseline so the badge means the same thing across backends).
_IN_DOMAIN = 0.4
_NEAR_DOMAIN = 0.25


def _endpoint_dir(endpoint: str) -> Path:
    return config.models_dir() / "chemprop" / endpoint


def _member_path(endpoint: str, i: int) -> Path:
    return _endpoint_dir(endpoint) / f"member_{i}.pt"


def _meta_path(endpoint: str) -> Path:
    return _endpoint_dir(endpoint) / "meta.json"


def _fps_path(endpoint: str) -> Path:
    return _endpoint_dir(endpoint) / "train_fps.npy"


def _max_tanimoto_numpy(q: np.ndarray, X: np.ndarray) -> float:
    """Max Tanimoto of binary vector q against rows of binary matrix X."""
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


def _build_model(task: str, scaler):
    """Construct one fresh D-MPNN. For regression, targets are standardized and
    unscaled at the output so predictions come back in the endpoint's real unit."""
    from chemprop import models, nn
    from chemprop.nn.transforms import UnscaleTransform

    mp = nn.BondMessagePassing(depth=_DEPTH, d_h=_D_H)
    agg = nn.MeanAggregation()
    if task == "classification":
        ffn = nn.BinaryClassificationFFN(n_tasks=1, input_dim=_D_H, hidden_dim=_D_H, n_layers=1)
    else:
        output_transform = UnscaleTransform.from_standard_scaler(scaler) if scaler is not None else None
        ffn = nn.RegressionFFN(
            n_tasks=1, input_dim=_D_H, hidden_dim=_D_H, n_layers=1,
            output_transform=output_transform,
        )
    return models.MPNN(mp, agg, ffn, batch_norm=True)


def _make_dataset(smiles: list[str], y: list[float] | None, scaler=None):
    """Build a MoleculeDataset. If a fitted scaler is given (regression), apply it."""
    from chemprop import data

    if y is None:
        dps = [data.MoleculeDatapoint.from_smi(s) for s in smiles]
    else:
        dps = [
            data.MoleculeDatapoint.from_smi(s, np.array([v], dtype=float))
            for s, v in zip(smiles, y)
        ]
    ds = data.MoleculeDataset(dps)
    if scaler is not None:
        ds.normalize_targets(scaler)
    return ds


def train_endpoint(endpoint: str) -> dict:
    """Train + persist a 5-member D-MPNN ensemble for one endpoint.

    Uses only the frozen train/valid splits (test never touched, §8). Returns a
    small summary dict.
    """
    warnings.filterwarnings("ignore")
    config.require_training_space()  # fail loudly if < 3 GB free (§4, DR-0007)
    import torch
    from lightning import pytorch as pl
    from lightning.pytorch.callbacks import EarlyStopping
    from sklearn.preprocessing import StandardScaler
    from chemprop import data, models

    spec = ENDPOINTS[endpoint]
    train, valid = load_training_data(endpoint)

    # Fit a target scaler on the train split only (regression). Fitting on train
    # alone keeps valid/test out of the normalization stats.
    scaler = None
    if spec.task == "regression":
        scaler = StandardScaler().fit(np.array(train.y, dtype=float).reshape(-1, 1))

    out_dir = _endpoint_dir(endpoint)
    out_dir.mkdir(parents=True, exist_ok=True)

    for i in range(N_MEMBERS):
        pl.seed_everything(i, verbose=False)
        torch.manual_seed(i)

        train_ds = _make_dataset(train.smiles, train.y, scaler)
        val_ds = _make_dataset(valid.smiles, valid.y, scaler)
        train_dl = data.build_dataloader(train_ds, batch_size=_BATCH_SIZE, shuffle=True, seed=i)
        val_dl = data.build_dataloader(val_ds, batch_size=_BATCH_SIZE, shuffle=False)

        model = _build_model(spec.task, scaler)
        early = EarlyStopping(monitor="val_loss", mode="min", patience=_PATIENCE)
        trainer = pl.Trainer(
            max_epochs=_MAX_EPOCHS,
            accelerator="cpu",
            devices=1,
            callbacks=[early],
            enable_progress_bar=False,
            logger=False,
            enable_checkpointing=False,
            enable_model_summary=False,
        )
        trainer.fit(model, train_dl, val_dl)
        models.save_model(_member_path(endpoint, i), model)

    # Training fingerprints for the applicability domain (numpy Tanimoto).
    X, _bvs, _kept = features.featurize_many(train.smiles)
    np.save(_fps_path(endpoint), X.astype(np.uint8))

    meta = {
        "endpoint": endpoint,
        "task": spec.task,
        "unit": spec.unit,
        "backend": BACKEND_NAME,
        "version": BACKEND_VERSION,
        "n_members": N_MEMBERS,
        "split": split_hash(endpoint),
        "n_train": len(train.smiles),
        "n_valid": len(valid.smiles),
        "arch": {"d_h": _D_H, "depth": _DEPTH, "max_epochs": _MAX_EPOCHS, "patience": _PATIENCE},
        "fp": {"radius": features.FP_RADIUS, "nbits": features.FP_NBITS},
    }
    _meta_path(endpoint).write_text(json.dumps(meta, indent=2))
    return {"endpoint": endpoint, "n_train": len(train.smiles), "n_members": N_MEMBERS, "task": spec.task}


class ChempropPredictor:
    name = BACKEND_NAME
    version = BACKEND_VERSION

    def __init__(self) -> None:
        self._members: dict[str, list] = {}
        self._meta: dict[str, dict] = {}
        self._fps: dict[str, np.ndarray] = {}

    def endpoints(self) -> list[str]:
        return [e for e in ENDPOINTS if _meta_path(e).exists() and _member_path(e, 0).exists()]

    def _load(self, endpoint: str):
        if endpoint in self._members:
            return
        import torch
        from chemprop import models

        if not _meta_path(endpoint).exists():
            raise FileNotFoundError(
                f"No trained Chemprop ensemble for {endpoint!r}. Run "
                f"`pocketmere train-admet --backend chemprop`."
            )
        self._meta[endpoint] = json.loads(_meta_path(endpoint).read_text())
        members = []
        for i in range(self._meta[endpoint]["n_members"]):
            p = _member_path(endpoint, i)
            if not p.exists():
                break
            m = models.load_model(p)
            m.eval()
            members.append(m)
        self._members[endpoint] = members
        self._fps[endpoint] = np.load(_fps_path(endpoint)) if _fps_path(endpoint).exists() else np.zeros((0, features.FP_NBITS), dtype=np.uint8)

    def predict(self, smiles: str, endpoint: str) -> Prediction:
        import torch
        from chemprop import data

        self._load(endpoint)
        spec = ENDPOINTS[endpoint]
        members = self._members[endpoint]
        if not members:
            raise FileNotFoundError(f"Chemprop ensemble for {endpoint!r} has no members on disk.")

        ds = _make_dataset([smiles], None)
        dl = data.build_dataloader(ds, batch_size=1, shuffle=False)
        batch = next(iter(dl))

        vals = []
        with torch.no_grad():
            for m in members:
                out = m(batch.bmg, batch.V_d, batch.X_d)
                vals.append(float(out.cpu().numpy().ravel()[0]))
        arr = np.array(vals, dtype=float)
        value = float(arr.mean())
        unc = float(arr.std())

        # Applicability: Morgan fingerprint Tanimoto to the training set.
        _bv, qarr = features.fingerprint(smiles)
        score = _max_tanimoto_numpy(qarr.astype(np.uint8), self._fps[endpoint])

        return Prediction(
            endpoint=endpoint,
            value=round(value, 4),
            unit=spec.unit,
            model_name=f"{BACKEND_NAME} (D-MPNN x{len(members)}, d_h={_D_H}, depth={_DEPTH})",
            model_version=BACKEND_VERSION,
            training_data=self._meta[endpoint]["split"],
            uncertainty=round(unc, 4),
            uncertainty_kind="ensemble_std",
            applicability=_applicability(score),
            applicability_score=round(score, 3),
        )

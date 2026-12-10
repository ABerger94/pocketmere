"""Chemprop backend tests.

The whole module is skipped when torch/chemprop are not installed, so the
torch-free default (`ml` extra) CI stays fast and green. When the `chemprop`
extra IS installed, one integration test trains a deliberately tiny ensemble
(1 member, 1 epoch — monkeypatched) to exercise the real
train -> save -> load -> predict -> evaluate path without a multi-minute run.
Full-size ensemble numbers live in docs/milestones/M2-validation-report.md.
"""

from __future__ import annotations

import os

import pytest

pytest.importorskip("torch", reason="chemprop extra not installed")
pytest.importorskip("chemprop", reason="chemprop extra not installed")

from pocketmere.ml import evaluate, registry  # noqa: E402
from pocketmere.ml import chemprop_backend as cp  # noqa: E402


def test_registry_registers_chemprop():
    # Constructing the predictor must not require any trained model on disk.
    registry._INSTANCES.clear()
    pred = registry.get_predictor("chemprop")
    assert pred.name == "chemprop-dmpnn"
    assert pred.endpoints() == [] or all(isinstance(e, str) for e in pred.endpoints())


def test_predict_without_model_raises(tmp_path, monkeypatch):
    monkeypatch.setenv("POCKETMERE_HOME", str(tmp_path))
    registry._INSTANCES.clear()
    pred = cp.ChempropPredictor()
    assert pred.endpoints() == []
    with pytest.raises(FileNotFoundError):
        pred.predict("CCO", "herg")


@pytest.fixture(scope="module")
def tiny_herg_home(tmp_path_factory):
    """Train a 1-member, 1-epoch hERG ensemble into an isolated home (fast)."""
    home = tmp_path_factory.mktemp("cphome")
    old = os.environ.get("POCKETMERE_HOME")
    os.environ["POCKETMERE_HOME"] = str(home)
    registry._INSTANCES.clear()
    # shrink the budget so the test is seconds, not minutes
    orig = (cp.N_MEMBERS, cp._MAX_EPOCHS, cp._PATIENCE, cp._D_H)
    cp.N_MEMBERS, cp._MAX_EPOCHS, cp._PATIENCE, cp._D_H = 1, 1, 1, 64
    try:
        cp.train_endpoint("herg")
        yield home
    finally:
        cp.N_MEMBERS, cp._MAX_EPOCHS, cp._PATIENCE, cp._D_H = orig
        registry._INSTANCES.clear()
        if old is None:
            os.environ.pop("POCKETMERE_HOME", None)
        else:
            os.environ["POCKETMERE_HOME"] = old


def test_chemprop_prediction_is_fully_labelled(tiny_herg_home):
    pred = cp.ChempropPredictor()
    assert "herg" in pred.endpoints()
    p = pred.predict("CC(=O)Oc1ccccc1C(=O)O", "herg")
    assert p.endpoint == "herg"
    assert 0.0 <= p.value <= 1.0                      # classification probability
    assert p.uncertainty is not None and p.uncertainty >= 0.0
    assert p.uncertainty_kind == "ensemble_std"
    assert p.model_name.startswith("chemprop-dmpnn")
    assert p.model_version == cp.BACKEND_VERSION
    assert p.training_data.startswith("hERG@")
    assert p.applicability in {"in_domain", "near_domain", "out_of_domain"}
    # every number is labelled through the shared Prediction shape
    item = p.to_item()
    assert item["model_name"] and item["model_version"] and item["unit"]
    assert item["method"].startswith("hERG@")


def test_chemprop_evaluate_reports_metrics(tiny_herg_home):
    registry._INSTANCES.clear()
    res = evaluate.evaluate_backend(cp.ChempropPredictor(), "herg")
    assert res["backend"] == "chemprop-dmpnn"
    assert res["n_scored"] > 0
    assert "roc_auc" in res["metrics"]
    assert res["split"].startswith("hERG@")

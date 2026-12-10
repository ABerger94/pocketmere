from __future__ import annotations

import os

import pytest

from pocketmere.ml import baseline, datasets, evaluate, features, registry
from pocketmere.ml.base import ENDPOINTS, split_hash
from pocketmere.ml.datasets import FrozenTestSplitError


@pytest.fixture(scope="module")
def herg_home(tmp_path_factory):
    """Train a baseline hERG model into an isolated project home."""
    home = tmp_path_factory.mktemp("mlhome")
    old = os.environ.get("POCKETMERE_HOME")
    os.environ["POCKETMERE_HOME"] = str(home)
    # make sure the global registry doesn't hand back a stale instance
    registry._INSTANCES.clear()
    try:
        baseline.train_endpoint("herg")
        yield home
    finally:
        registry._INSTANCES.clear()
        if old is None:
            os.environ.pop("POCKETMERE_HOME", None)
        else:
            os.environ["POCKETMERE_HOME"] = old


def test_fingerprint_dims():
    _bv, arr = features.fingerprint("CCO")
    assert arr.shape == (features.FP_NBITS,)
    assert arr.sum() > 0


def test_test_split_guard_blocks_training_access():
    with pytest.raises(FrozenTestSplitError):
        datasets.load_test("herg")  # no _caller => refused


def test_test_split_reachable_for_evaluation():
    t = datasets.load_test("herg", _caller="evaluate")
    assert len(t.smiles) == len(t.y) > 0


def test_training_data_is_train_plus_valid():
    train, valid = datasets.load_training_data("herg")
    assert len(train.smiles) > len(valid.smiles) > 0


def test_split_hash_nonempty():
    assert split_hash("herg").startswith("hERG@")


def test_baseline_prediction_is_fully_labelled(herg_home):
    p = baseline.BaselinePredictor().predict("CCO", "herg")
    assert p.endpoint == "herg"
    assert 0.0 <= p.value <= 1.0            # classification probability
    assert p.uncertainty is not None and p.uncertainty >= 0.0
    assert p.uncertainty_kind == "tree_variance"
    assert p.model_name and p.model_version
    assert p.training_data.startswith("hERG@")
    assert p.applicability in {"in_domain", "near_domain", "out_of_domain"}
    item = p.to_item()
    for k in ("endpoint", "value", "unit", "model_name", "model_version", "uncertainty_kind"):
        assert item[k] is not None or k == "uncertainty"


def test_training_molecule_is_in_domain(herg_home):
    # A molecule taken from the training set must score as in-domain (sanity).
    train, _ = datasets.load_training_data("herg")
    p = baseline.BaselinePredictor().predict(train.smiles[0], "herg")
    assert p.applicability_score >= 0.99
    assert p.applicability == "in_domain"


def test_evaluate_reports_metrics(herg_home):
    res = evaluate.evaluate_backend(baseline.BaselinePredictor(), "herg")
    assert res["n_scored"] > 0
    assert "roc_auc" in res["metrics"]
    assert res["split"].startswith("hERG@")


def test_registry_predict_all(herg_home):
    registry._INSTANCES.clear()
    items = registry.predict_all("CCO", backend="baseline")
    endpoints = {it["endpoint"] for it in items}
    assert "herg" in endpoints  # only herg is trained in this isolated home
    for it in items:
        assert it["model_name"] and it["model_version"] and it["unit"]


def test_unknown_backend_raises():
    with pytest.raises(KeyError):
        registry.get_predictor("nope")


def test_training_fails_loudly_when_disk_low(tmp_path, monkeypatch):
    # §4 / DR-0007: refuse to train with < 3 GB free, rather than fill the disk.
    from pocketmere import config

    monkeypatch.setenv("POCKETMERE_HOME", str(tmp_path))
    tiny = config.DiskStatus(path=str(tmp_path), total_bytes=10 * 1024**3, free_bytes=1 * 1024**3)
    monkeypatch.setattr(config, "disk_status", lambda path=None: tiny)
    with pytest.raises(config.InsufficientDiskSpace):
        baseline.train_endpoint("herg")

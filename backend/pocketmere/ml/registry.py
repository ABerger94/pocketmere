"""Backend registry: lazy, single-resident heavy model (design doc §4 RAM rule).

M2 registers the torch-free `baseline` backend. The `chemprop` backend is
registered in M2-4 behind the same interface; importing torch is deferred until
that backend is actually requested, so `baseline` works with no torch installed.
"""

from __future__ import annotations

from typing import Callable

from .base import ENDPOINTS, PropertyPredictor

# name -> zero-arg factory (import-light; heavy imports happen inside the factory)
_FACTORIES: dict[str, Callable[[], PropertyPredictor]] = {}
_INSTANCES: dict[str, PropertyPredictor] = {}


def register(name: str, factory: Callable[[], PropertyPredictor]) -> None:
    _FACTORIES[name] = factory


def _baseline_factory() -> PropertyPredictor:
    from .baseline import BaselinePredictor

    return BaselinePredictor()


def _chemprop_factory() -> PropertyPredictor:
    # Heavy import (torch/chemprop/lightning) deferred to first use.
    from .chemprop_backend import ChempropPredictor

    return ChempropPredictor()


register("baseline", _baseline_factory)
register("chemprop", _chemprop_factory)


def available() -> list[str]:
    return list(_FACTORIES)


def get_predictor(name: str) -> PropertyPredictor:
    if name not in _FACTORIES:
        raise KeyError(f"Unknown backend {name!r}. Available: {available()}")
    if name not in _INSTANCES:
        _INSTANCES[name] = _FACTORIES[name]()
    return _INSTANCES[name]


def predict_all(smiles: str, backend: str = "baseline") -> list[dict]:
    """Predict every endpoint the backend has a model for; return labelled items."""
    predictor = get_predictor(backend)
    items = []
    for endpoint in ENDPOINTS:
        if endpoint in predictor.endpoints():
            items.append(predictor.predict(smiles, endpoint).to_item())
    return items

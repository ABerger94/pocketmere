"""Frozen TDC dataset access with a hard test-split guard (§8).

Training code may only ever receive train/valid. The test split is reachable
only through `load_test` (used by evaluation), so "never tune on the test split"
is enforced structurally, not by convention.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from .. import config


@dataclass
class Split:
    smiles: list[str]
    y: list[float]


class FrozenTestSplitError(RuntimeError):
    """Raised if training code tries to pull the frozen test split (§8)."""


def _load_csv(endpoint: str, split: str) -> Split:
    path = config.datasets_dir() / "tdc" / endpoint / f"{split}.csv"
    if not path.exists():
        raise FileNotFoundError(
            f"Frozen dataset missing: {path}. Run tools/acquire_tdc.py in an "
            f"isolated env to regenerate (see DR-0006)."
        )
    smiles: list[str] = []
    y: list[float] = []
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            smiles.append(row["smiles"])
            y.append(float(row["y"]))
    return Split(smiles=smiles, y=y)


def load_training_data(endpoint: str) -> tuple[Split, Split]:
    """Return (train, valid). Never returns test (§8 guard)."""
    return _load_csv(endpoint, "train"), _load_csv(endpoint, "valid")


def load_test(endpoint: str, _caller: str = "") -> Split:
    """Return the frozen held-out test split. Evaluation only.

    `_caller` must be the literal "evaluate" — a lightweight tripwire so training
    paths cannot accidentally pull test data.
    """
    if _caller != "evaluate":
        raise FrozenTestSplitError(
            "The frozen test split is for evaluation only (§8: never tune on test). "
            "Call load_test(endpoint, _caller='evaluate') from evaluation code."
        )
    return _load_csv(endpoint, "test")

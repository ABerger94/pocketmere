"""ADMET prediction: shared types and endpoint metadata (DR-0005).

A `Prediction` maps onto the M1 `predictions` table and the `DescriptorItem` API
shape, so ADMET predictions flow through the same "every number labelled"
machinery as descriptors — now with `training_data` (TDC split) and real
`uncertainty` populated.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol

from .. import config

Task = Literal["regression", "classification"]


@dataclass(frozen=True)
class EndpointSpec:
    key: str
    label: str
    task: Task
    unit: str
    # higher_is_concerning: for classification, whether value near 1 is a liability
    higher_is_concerning: bool


# The four M2 endpoints (Alek's ruling). Metadata mirrors datasets/tdc/*/split.json.
ENDPOINTS: dict[str, EndpointSpec] = {
    "solubility": EndpointSpec("solubility", "Aqueous solubility", "regression", "log(mol/L)", False),
    "caco2": EndpointSpec("caco2", "Caco-2 permeability", "regression", "log(10^-6 cm/s)", False),
    "herg": EndpointSpec("herg", "hERG blockade", "classification", "probability(blocker)", True),
    "ames": EndpointSpec("ames", "Ames mutagenicity", "classification", "probability(mutagenic)", True),
}


@dataclass
class Prediction:
    endpoint: str
    value: float
    unit: str
    model_name: str          # backend + checkpoint tag, e.g. "baseline-rf"
    model_version: str
    training_data: str       # TDC name + split hash (§5.2 label)
    uncertainty: float | None
    uncertainty_kind: str    # "ensemble_std" | "tree_variance" | "none"
    applicability: str       # "in_domain" | "near_domain" | "out_of_domain"
    applicability_score: float  # max Tanimoto to training set [0,1]

    def to_rich(self) -> dict[str, Any]:
        """Full labelled record for the API/UI, including applicability + endpoint meta."""
        spec = ENDPOINTS[self.endpoint]
        return {
            "endpoint": self.endpoint,
            "label": spec.label,
            "task": spec.task,
            "higher_is_concerning": spec.higher_is_concerning,
            "value": self.value,
            "unit": self.unit,
            "model_name": self.model_name,
            "model_version": self.model_version,
            "training_data": self.training_data,
            "uncertainty": self.uncertainty,
            "uncertainty_kind": self.uncertainty_kind,
            "applicability": self.applicability,
            "applicability_score": self.applicability_score,
        }

    def to_item(self) -> dict[str, Any]:
        """Shape compatible with the M1 predictions table / DescriptorItem."""
        return {
            "endpoint": self.endpoint,
            "value": self.value,
            "unit": self.unit,
            "model_name": self.model_name,
            "model_version": self.model_version,
            "method": self.training_data,
            "uncertainty": self.uncertainty,
            "uncertainty_kind": self.uncertainty_kind,
            "evidence_refs": [self.training_data, f"applicability:{self.applicability}"],
        }


class PropertyPredictor(Protocol):
    name: str
    version: str

    def endpoints(self) -> list[str]: ...
    def predict(self, smiles: str, endpoint: str) -> Prediction: ...


def split_hash(endpoint: str) -> str:
    """Short hash tag for an endpoint's frozen split (from split.json)."""
    sj = config.datasets_dir() / "tdc" / endpoint / "split.json"
    if not sj.exists():
        return "nosplit"
    meta = json.loads(Path(sj).read_text())
    test_sha = meta.get("sha256", {}).get("test", "")
    return f"{meta.get('tdc_name', endpoint)}@{test_sha[:12]}"

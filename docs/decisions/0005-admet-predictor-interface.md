# DR-0005 — ADMET prediction: one pluggable interface, Chemprop first

**Date:** 2026-12-10
**Status:** Accepted
**Context milestone:** M2
**Decider:** Alek (2026-12-10 ruling: "both, Chemprop first"); documented by Claude.

## Decision

Define a single `PropertyPredictor` interface. Ship a **Chemprop** backend first;
leave **DeepChem** as a second backend behind the same interface (not built in
M2 unless Chemprop proves inadequate). A trivial **RDKit-fingerprint + scikit-learn
baseline** backend is also provided as the always-available Tier-L-light fallback
(see §4/CPU rationale below).

## The interface (M2)

```python
class PropertyPredictor(Protocol):
    name: str          # e.g. "chemprop"
    version: str
    def endpoints(self) -> list[str]: ...
    def predict(self, smiles: str, endpoint: str) -> Prediction: ...

@dataclass
class Prediction:
    endpoint: str
    value: float
    unit: str
    model_name: str        # backend + checkpoint id
    model_version: str
    training_data: str     # TDC benchmark name + split hash (§5.2 label)
    uncertainty: float | None
    uncertainty_kind: str  # "ensemble_std" | "mc_dropout" | "none"
    applicability: str     # in/out-of-domain flag (Tanimoto to train set)
```

`Prediction` maps 1:1 onto the existing `predictions` table (DR-0004) and the
`DescriptorItem` API shape (M1) — so ADMET predictions flow through the *same*
"every number labelled" machinery as descriptors, with `training_data` and real
`uncertainty` now populated.

## Rationale

- **Alek's ruling.** Both frameworks, Chemprop first.
- **Chemprop fits §4.** Chemprop 2.x (D-MPNN) is purpose-built for molecular
  property prediction, pure-Python, and trains small ADMET models on CPU in
  minutes (the TDC ADMET sets are small — see DR-0007 sizes). Uncertainty comes
  free from an ensemble (train N models, report mean + std).
- **DeepChem deferred, not dropped.** DeepChem is a larger toolkit with a heavier
  install and RAM footprint; keeping it behind the interface honours the ruling
  without paying its weight in M2. It becomes a second backend when a model it
  has and Chemprop lacks is needed.
- **Pretrained vs trained-on-frozen-splits.** Chemprop does not ship canonical
  pretrained ADMET checkpoints. "Pretrained models" (§5.2) is therefore realised
  honestly as: **train on the frozen TDC *train* split, evaluate on the frozen
  *held-out* split (§8), then ship the trained checkpoint for inference.** The
  checkpoint and its split hash are recorded as provenance. We never tune on the
  test split and quote agreement as validation (§8).

## CPU reality and the baseline backend

The ASUS is a 2013 i7-4700HQ, CPU-only. Chemprop training is feasible there but
not instant. To keep M2 honest and the app always functional (§4 "app must work
fully with heavy tiers absent"), M2 also ships an **RDKit Morgan-fingerprint +
scikit-learn** backend (e.g. random forest / ridge). It is fast on CPU, needs no
torch, and gives a labelled baseline + a sanity check against Chemprop. Both are
evaluated on the *same* frozen TDC splits so their numbers are comparable.

The predictor used for any shown number is always named in the label, so the user
always knows whether a value came from Chemprop or the baseline.

## Consequences

- Torch becomes a dependency, but only in an optional `ml` extra (DR-0006) — the
  M1 install stays lean; the baseline backend works without torch.
- Loading one model at a time (§4 RAM rule) is enforced by the backend registry
  (lazy-load, single resident heavy model).

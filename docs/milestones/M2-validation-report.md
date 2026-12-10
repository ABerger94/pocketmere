# M2 Validation Report — baseline vs. Chemprop on frozen TDC ADMET splits

**Date:** 2026-12-10
**Milestone:** M2 (ADMET property prediction)
**Author:** Claude (build), under Alek's direction.
**Rule of this report (design doc §2, §8):** these are *model estimates*, not
measured values and not claims of safety or efficacy. Numbers are reported as
they came out — including where the fancier model is worse. No cherry-picking.

## Method

- **Data:** TDC ADMET Benchmark Group, four endpoints, vendored as frozen,
  sha256-hashed CSVs (`datasets/tdc/<endpoint>/`, DR-0007). The **official TDC
  test split** is used verbatim and is reachable only from evaluation code; a
  runtime guard (`FrozenTestSplitError`) prevents training paths from reading it
  (design doc §8, "never tune on the test split").
- **Backends (same `PropertyPredictor` interface):**
  - **baseline** — RDKit Morgan fingerprints (ECFP4, 2048 bits) + scikit-learn
    RandomForest (200 trees). Uncertainty = per-tree spread.
  - **chemprop** — Chemprop 2.3.1 D-MPNN, **5-member ensemble** (Alek's N=5).
    Value = ensemble mean; uncertainty = ensemble standard deviation. Regression
    targets standardized on the train split only and unscaled at the output.
- **Metrics:** regression → MAE, RMSE, R²; classification → ROC-AUC, PR-AUC
  (scikit-learn). Reported on every test molecule that parses (coverage shown).
- **Environment:** Linux cloud container, CPU-only, Python 3.13.18, torch
  2.15.0+cpu. This proves the pipeline; **on-ASUS CPU timing is Alek's witness**
  (design doc §1: "a receipt is not a witness").

## Results (frozen held-out TDC test split)

| Endpoint | Task | n(test) | Metric | Baseline (RF) | Chemprop (D-MPNN ×5) |
|---|---|---|---|---|---|
| solubility | regression | 1995/1997 | MAE / RMSE / R² | MAE 1.3778 · RMSE 1.7526 · R² 0.4159 | MAE 0.7789 · RMSE 1.0828 · **R² 0.7771** |
| caco2 | regression | 182/182 | MAE / RMSE / R² | MAE 0.4216 · RMSE 0.5235 · **R² 0.4183** | MAE 0.4959 · RMSE 0.6171 · R² 0.1916 |
| herg | classification | 132/132 | ROC-AUC / PR-AUC | **ROC-AUC 0.7778** · PR-AUC 0.8816 | ROC-AUC 0.7047 · PR-AUC 0.8479 |
| ames | classification | 1457/1457 | ROC-AUC / PR-AUC | ROC-AUC 0.8378 · PR-AUC 0.8847 | **ROC-AUC 0.8516** · PR-AUC 0.8931 |

(Coverage: solubility 0.999 both; caco2/herg/ames 1.0 both. The two solubility
misses are SMILES RDKit could not featurize; they are excluded, not imputed.)

Splits evaluated (hash tags, from `split.json`):
`Solubility_AqSolDB@5a5fed62dbfe`, `Caco2_Wang@2f77620702a7`,
`hERG@c49458e6ffed`, `AMES@56df663b628b`.

## Honest interpretation

The result is **mixed, and splits cleanly by dataset size**:

- **Chemprop wins on the two large sets** — solubility (7,187 train: R² 0.42 →
  **0.78**) and Ames (5,239 train: ROC-AUC 0.838 → **0.852**).
- **Chemprop loses on the two small sets** — Caco-2 (656 train: R² 0.42 →
  **0.19**) and hERG (471 train: ROC-AUC 0.778 → **0.70**).

This is the textbook pattern: a message-passing neural net needs a few thousand
labelled molecules to beat a RandomForest on ECFP fingerprints; on a few hundred
it over/under-fits and the strong fingerprint baseline wins. Nothing here was
tuned on the test split, so these are the numbers the frozen protocol produced.

**Design consequence:** keep **both** backends and let the choice be per-endpoint
rather than global. The pluggable interface (DR-0005) already supports this; the
app ships both, the UI defaults to Chemprop when its models are present and falls
back to baseline, and this table is the evidence for which to trust where. Neither
model is "the answer"; each number is shown with its uncertainty and an
applicability flag.

## Worked example — aspirin (`CC(=O)Oc1ccccc1C(=O)O`)

| Endpoint | Baseline value ± unc (applicability) | Chemprop value ± unc (applicability) |
|---|---|---|
| solubility (log mol/L) | −1.871 ± 0.364 (in_domain 1.00) | −1.553 ± 0.273 (in_domain 1.00) |
| caco2 (log 10⁻⁶ cm/s) | −4.674 ± 0.443 (near_domain 0.36) | −4.616 ± 0.115 (near_domain 0.36) |
| hERG (P blocker) | 0.69 ± 0.463 (near_domain 0.31) | 0.0002 ± 0.0003 (near_domain 0.31) |
| ames (P mutagenic) | 0.07 ± 0.255 (in_domain 0.86) | 0.042 ± 0.034 (in_domain 0.86) |

Two things this example makes concrete and honest:
1. The backends **disagree sharply on hERG** (0.69 vs ~0.000). That disagreement
   is itself information; it is why the panel always shows which model produced a
   number and its uncertainty, and why hERG is a small-data endpoint where the
   baseline currently scores better (table above).
2. Aspirin's predicted aqueous solubility (~−1.6 to −1.9 log mol/L) is in the
   right range (AqSolDB experimental logS ≈ −1.7), and both models score it
   **in-domain** for solubility — but this is a sanity check, not a validation
   claim; the validation claim is the frozen-split table above.

## CPU training cost (cloud; ASUS is Alek's witness)

5-member ensembles, Linux cloud CPU (4 threads; early members ran while a
baseline job contended for cores, so these are upper-ish bounds):

| Endpoint | Train molecules | Wall time (5 members) |
|---|---|---|
| hERG | 471 | ~125 s |
| Caco-2 | 656 | ~495 s |
| Ames | 5,239 | ~634 s |
| solubility | 7,187 | ~1,083 s |

The 2013 ASUS i7-4700HQ (no GPU) will be **slower than this**. Alek's ruling
"baseline-only fallback is fine" stands: if training the Chemprop ensemble on the
ASUS is impractical, the torch-free baseline delivers a fully-labelled M2 on its
own, and the Chemprop models can be trained later on the future desktop and
dropped into `data/models/chemprop/`. The baseline needs no torch and trained all
four endpoints on the same cloud CPU in about a minute.

## Reproduction

```bash
# baseline (torch-free)
pip install -e ".[ml]"
pocketmere train-admet --backend baseline
pocketmere eval-admet  --backend baseline

# chemprop (adds CPU torch)
pip install -e ".[chemprop]"          # ASUS: PyPI torch wheel is already CPU
pocketmere train-admet --backend chemprop
pocketmere eval-admet  --backend chemprop
```

Models are written under `<POCKETMERE_HOME>/data/models/` and are **not**
committed (they are rebuilt from the frozen splits; `data/` is gitignored). The
frozen splits and their hashes are committed, so anyone can reproduce these
numbers exactly.

# DR-0007 — M2 validation discipline, uncertainty, and resource budgets

**Date:** 2026-12-10
**Status:** Accepted
**Context milestone:** M2
**Decider:** Claude, per design doc §8 (validation frozen before results), §4 (CPU/disk), §5.2 (labels).

## 1. Frozen TDC splits (§8)

- Each endpoint's dataset is pulled **once** via an isolated acquisition step
  (DR-0006: no PyTDC in the app) using **TDC's official benchmark split** (the
  scaffold split TDC defines for its ADMET Benchmark Group), then written to
  `data/tdc/<endpoint>/{train,valid,test}.csv` with a `split.json` recording the
  TDC dataset name, split type, row counts, and a **sha256 of each file**.
- These frozen files are committed (they are small — see §5). The split hash is
  stored on every model run and every prediction (`training_data` label), so a
  number can always be traced to the exact split it was validated on.
- **The test split is never read during training or tuning.** Calibration/early
  stopping use the `valid` split only. We never tune on `test` and quote
  agreement as validation (§8, verbatim). A test-set-touch guard is enforced in
  code (the loader refuses to hand `test` to training routines).

## 2. Endpoints (Alek's ruling: all four)

| Endpoint | TDC set | Task | Primary metric |
|---|---|---|---|
| Aqueous solubility | Solubility_AqSolDB | regression | MAE / RMSE |
| Caco-2 permeability | Caco2_Wang | regression | MAE |
| hERG blockade | hERG | classification | ROC-AUC / PRAUC |
| Ames mutagenicity | AMES | classification | ROC-AUC |

Metrics are reported on the frozen `test` split **whatever the numbers say**
(§9 M2 exit gate). A weak result is reported, not hidden or re-split.

## 3. Uncertainty (every number labelled — §5.2)

- **Chemprop backend:** ensemble of N models (default N=5, different seeds) on
  the same frozen train split; the prediction is the ensemble **mean**, the
  uncertainty is the ensemble **standard deviation** (`uncertainty_kind =
  "ensemble_std"`). Classification reports predicted probability + ensemble std.
- **Baseline backend:** RF gives per-tree variance (`ensemble_std`); ridge/logistic
  report `uncertainty_kind = "none"` with an explicit domain-applicability flag.
- **Applicability domain:** every prediction carries a max-Tanimoto-to-train-set
  flag (in/near/out of domain). An out-of-domain prediction is shown greyed with
  a warning — a model estimate far from its training data is low-evidence (§3.4).
- No endpoint value is ever surfaced without model + version + training-split hash
  + uncertainty. Reuses the M1 `predictions` table and `DescriptorItem` shape.

## 4. Resource budgets (§4)

- **Disk, fail-loud.** Before any model/dataset download, `config.require_free_space`
  (M1, uses `shutil.disk_usage`, not WMI) checks a configurable ceiling. Default
  M2 budget: **refuse if < 3 GB free** on the `data` drive (E: on the ASUS). All
  caches — torch hub, chemprop checkpoints, TDC CSVs — are forced under
  `E:\pocketmere\data` (env: `TORCH_HOME`, chemprop `--save-dir`), never C:.
  **Confirm the ceiling with Alek** (M2 plan open question).
- **CPU time, budgeted + cancellable.** Training runs under an explicit per-model
  wall-clock budget with progress + cancel (§4 "batch jobs resumable and
  cancellable"). The **first** M2 build step is a CPU smoke test: train one small
  model (hERG, the smallest set) end-to-end on this hardware class and record the
  real minutes, before committing to all four × N-ensemble. If Chemprop training
  is impractical on the i7-4700HQ, the baseline backend still delivers a labelled,
  validated M2 and the Chemprop gap is escalated to Alek (not silently dropped).
- **One heavy model resident at a time** (§4 RAM): the backend registry lazy-loads
  and evicts.

## 5. Dataset footprint (to be measured at acquisition, B-2)

TDC ADMET sets are small (hundreds–thousands of rows; CSVs typically < a few MB
each). Exact sizes + row counts are recorded in each `split.json` at acquisition
and reported in the buildout log. (The cloud probe that would have measured them
is blocked by PyTDC's incompatibility, DR-0006 — so this is measured in the
isolated acquisition env, not guessed here.)

## 6. Honesty carry-over (§2, §3.4)

- No endpoint is described with clinical-claim language; the M1 language-rule test
  extends to any M2-authored endpoint descriptions.
- Ranking (M5) will consume these labelled predictions; M2 only produces them,
  each with effect + uncertainty + evidence (split hash) + applicability, so a
  poorly-supported large prediction is visibly poorly-supported.

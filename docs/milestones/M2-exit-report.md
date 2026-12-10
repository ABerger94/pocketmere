# M2 — Exit Report

**Date:** 2026-12-10
**Branch:** `claude/fervent-darwin-gtzrs9` (M2 docs → M2-1 → M2-2 → M2-3 → M2-4 → this).
**Pushed to the branch; PR #2 open against `main`. Not merged** (design doc §10;
Alek merges after witnessing on the ASUS).

## Exit gate — criterion by criterion (M2 plan §9)

| # | Exit criterion | Status | Evidence |
|---|---|---|---|
| 1 | Each of 4 endpoints trained on frozen TDC **train** split, evaluated on frozen **test** split, metrics reported (good or bad) | ✅ met (cloud) | `docs/milestones/M2-validation-report.md` — full table, both backends |
| 2 | Importing a molecule now also yields ADMET predictions, each labelled with model + version + training-split hash + uncertainty + applicability | ✅ met (cloud) | `service.compute_admet`, `POST /api/molecules/{id}/admet`, `PropertyPanel`; `Prediction` dataclass forces every field |
| 3 | No endpoint value appears unlabelled (§5.2); language-rule test green | ✅ met | `test_intervention_language.py` green; `Prediction.to_rich/to_item` carry labels; UI shows model+split+unit+uncertainty |
| 4 | Baseline and Chemprop both evaluated on the **same** frozen splits, comparable | ✅ met (cloud) | validation report table (same split hashes for both backends) |
| 5 | §4 budgets: disk fail-loud guard active; bounded CPU; **installable on the ASUS** | ◑ partial | 3 GB fail-loud guard now wired into both `train_endpoint`s (`config.require_training_space`), tested; CPU bounded (N=5 + early stopping); **ASUS install + Chemprop CPU timing is Alek's witness — open item B-3** |

**M2 is functionally complete and verified in the cloud.** The one open item is
**B-3** — the ASUS install of the `chemprop` extra and the real CPU training time
on the i7-4700HQ, which the protocol assigns to Alek as witness (as B-1 was for
M1). Baseline-only is an accepted fallback (Alek's ruling).

## What shipped

- **Predictor interface** (`ml/base.py`, DR-0005): `PropertyPredictor` protocol,
  `Prediction` (value + unit + model + version + training_data + uncertainty +
  uncertainty_kind + applicability + score), 4 `EndpointSpec`s, `split_hash`.
- **Frozen data** (`datasets/tdc/`, M2-1): solubility / Caco-2 / hERG / Ames as
  hashed CSVs; isolated acquisition tool; **no PyTDC dependency** in the app.
  Hard test-split guard (`FrozenTestSplitError`) so training can't read test.
- **Baseline backend** (`ml/baseline.py`): RDKit ECFP4/2048 + RandomForest,
  tree-variance uncertainty, Tanimoto applicability domain. Torch-free.
- **Chemprop backend** (`ml/chemprop_backend.py`, M2-4): D-MPNN 5-member
  ensemble, ensemble-std uncertainty, same applicability domain, lazy torch
  import. Behind the same interface.
- **Persistence + API** (M2-3): predictions stored via the M1 `predictions`
  table; `GET /api/admet/backends`, `POST/GET /api/molecules/{id}/admet`.
- **UI** (`PropertyPanel`): per-endpoint value ± uncertainty, model, split hash,
  applicability badge (out-of-domain greyed), backend selector (Chemprop first,
  baseline fallback), "model estimate, not measured" note. Mobile-first.
- **CLI**: `pocketmere train-admet` / `eval-admet` (`--backend`, `--endpoints`).
- **Docs**: DR-0005/0006/0007, M2 plan, this report, the validation report;
  DR-0003/0006 addenda on the rdkit 2026.9.2 unification; `requirements-ml.lock.txt`.

## Headline numbers (frozen held-out TDC test; full table in the validation report)

- solubility R²: baseline **0.42** → Chemprop **0.78**
- Caco-2 R²: baseline **0.42** → Chemprop **0.19**
- hERG ROC-AUC: baseline **0.78** → Chemprop **0.70**
- Ames ROC-AUC: baseline **0.84** → Chemprop **0.85**

Chemprop wins on the two large datasets and loses on the two small ones — the
expected data-size pattern. **Both backends ship; the choice is per-endpoint.**
Reported exactly as measured, no tuning on test.

## Tests / build

- `pytest`: **46 passed** (M1 + ML + ADMET API + Chemprop wiring + disk guard;
  the Chemprop test auto-skips when torch is absent, keeping the torch-free CI
  green). `tsc --noEmit` + `vite build` green.

## Honesty ledger (§2)

- Every ADMET number carries model, version, training-split hash, uncertainty,
  and an in/near/out-of-domain flag. No unlabelled numbers.
- No "treatment/therapy/effective/cure" language; checker test green.
- Structures are user-supplied or RDKit-parsed; none invented.
- Where the neural model is worse (Caco-2, hERG), the report says so plainly.

## Open items

- **B-3 (new):** ASUS install of the `chemprop` extra + real CPU training time on
  the i7-4700HQ (Alek witness). Baseline-only fallback accepted if impractical.
- See `docs/assumptions-and-blockers.md` for the full list.

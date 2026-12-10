# M2 — Property panel — Milestone Plan

**Date opened:** 2026-12-10
**Branch:** `claude/fervent-darwin-gtzrs9` (restarted from merged `main` after M1)
**Design doc:** §5.2 (property panel), §6 (TDC), §8 (validation), §9 (M2 exit).
**Status:** docs-first. **Code starts only on Alek's sign-off of this plan.**

## Goal

Add predicted ADMET endpoints to a molecule, each labelled with model, version,
training-data source (TDC benchmark + frozen-split hash), and uncertainty — and
report a frozen held-out TDC evaluation for each, whatever the numbers say.

## Alek's rulings (2026-12-10)

- Framework: **both, Chemprop first**, behind one pluggable interface (DR-0005).
- Endpoints: **all four** — aqueous solubility, Caco-2 permeability, hERG, Ames.

## Exit gate (§9)

> Chemprop/DeepChem ADMET predictions with provenance + uncertainty labels.
> *Exit:* frozen TDC held-out evaluation reported, whatever the numbers say.

Concretely, M2 is done when:

1. Each of the 4 endpoints has a model trained on its **frozen TDC train split**,
   evaluated on the **frozen held-out test split**, with metrics reported (MAE/RMSE
   for regression, ROC-AUC for classification) — good or bad.
2. Importing a molecule (M1 flow) now also yields ADMET predictions, each carrying
   model + version + training-split hash + uncertainty + applicability-domain flag.
3. No endpoint value appears unlabelled anywhere (§5.2); language-rule test green.
4. The baseline (RDKit-fingerprint + sklearn) and Chemprop backends are both
   evaluated on the *same* frozen splits, so their numbers are comparable.
5. Runs within §4 budgets: disk fail-loud guard active; per-model CPU budget with
   progress/cancel; verified installable on the ASUS (Alek witness, as in M1).

## Work breakdown (each step: tests green, buildout log updated)

0. **CPU/dep smoke test (FIRST).** In the `ml` venv: install the `ml` extra,
   verify `descriptastorus` + `cuik_molmaker_pin` come from Windows wheels (A-7),
   train one small model (hERG) end-to-end, record real CPU minutes. Freeze
   `backend/requirements-ml.lock.txt`. If impractical on the i7-4700HQ → escalate
   to Alek; baseline-only still yields a labelled M2.
1. **Data acquisition (B-2).** Isolated step fetches the 4 TDC sets with official
   benchmark splits → `data/tdc/<endpoint>/{train,valid,test}.csv` + `split.json`
   (name, split type, row counts, sha256). Commit frozen CSVs. App never imports tdc.
2. **Predictor interface + registry** (DR-0005): `PropertyPredictor`, `Prediction`,
   lazy single-resident loader, test-split-touch guard.
3. **Baseline backend** (torch-free): Morgan fp + RF/ridge; per-endpoint train +
   frozen-split eval; uncertainty from tree variance.
4. **Chemprop backend**: D-MPNN ensemble (N=5), mean + std uncertainty;
   train on frozen split, eval on test; checkpoints under `data/` with split hash.
5. **Persistence + API**: store predictions (reuse M1 `predictions` table);
   endpoints to compute/fetch ADMET for a molecule; evaluation report endpoint.
6. **UI property panel**: per-endpoint value + unit + model + uncertainty +
   applicability flag; out-of-domain greyed; "model estimate, not measured" note.
7. **Validation report**: committed markdown with each endpoint's frozen-split
   metrics (honest), plus baseline-vs-Chemprop comparison.

## Open questions for Alek (before/at code)

1. **Disk ceiling** for the fail-loud guard (DR-0007 default: refuse if < 3 GB
   free on E:). Confirm or set a number.
2. **Chemprop ensemble size** N (default 5). Lower = faster on CPU, cruder
   uncertainty.
3. If the CPU smoke test (step 0) shows Chemprop training is too slow on the
   i7-4700HQ, **baseline-only M2 now + Chemprop on the future desktop** — OK?

## Out of scope for M2 (named, not assumed)

- Targets / docking / ranking / generation (M3–M6).
- DeepChem backend implementation (interface reserved; built only if needed).
- Live ADMET from any paid service (none; $0 rule).

## Risks (surfaced, per §10)

- **R-1 (resolved by design):** PyTDC conflicts with the M1 RDKit/numpy pins →
  quarantined to an isolated acquisition env; app has no PyTDC dep (DR-0006).
- **R-2:** `descriptastorus`/`cuik_molmaker_pin` Windows installability (A-7).
- **R-3 (materialized, managed):** Chemprop CPU training is real but slow. On
  cloud CPU the four 5-member ensembles took ~2/8/11/18 min (hERG/Caco-2/Ames/
  solubility); the 2013 ASUS will be slower → tracked as **B-3**. Baseline-only
  fallback is accepted (Alek's ruling), so this does not block M2.

## Outcome (2026-12-10)

M2 shipped all 4 endpoints on both backends with frozen-split evaluation; see
`M2-exit-report.md` and `M2-validation-report.md`. Honest headline: Chemprop
beats the baseline on the two large datasets (solubility, Ames) and loses on the
two small (Caco-2, hERG), so both backends ship and the choice is per-endpoint.
Pushed; PR #2 open against `main`; not merged. Open item: B-3 (ASUS witness).

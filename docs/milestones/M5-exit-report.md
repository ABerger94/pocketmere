# M5 — Ranking + reports — exit report

**Date:** 2026-12-11 · **Builder:** Milk (Alek's order; Claude Code
subscription ended) · **Branch:** `milk/m5-ranking-reports` (local,
unpushed — push/PR/install on Alek's word)

## Exit gate (design doc §9)

> Shortlist logic per §3.4, exportable honest report, language-rule
> test green. *Exit:* known actives/inactives sanity check passed or
> failure analyzed in writing.

**Met in the build environment; ASUS witness pending (Alek).**

1. **Shortlist logic (§3.4):** `backend/pocketmere/ranking.py` groups
   docking runs into candidates per target and reports, individually:
   best Vina affinity (engine + run), uncertainty (pose spread +
   replicate spread, DR-0012 heuristic, labelled as such), support
   class (measured / robust / moderate / thin / unranked), measured
   activity where the candidate matches a known ligand, ADMET values
   with model labels (or "not computed — missing evidence"), and
   adverse-property flags with thresholds. No composite score.
   Ordering: support class, then uncertainty-adjusted affinity; any
   demotion of a better raw score carries a written explanation.
   Unranked candidates (no successful dock) are listed with failure
   reasons and no invented score.
2. **API:** `GET /api/targets/{id}/ranking`,
   `GET /api/targets/{id}/report.md` (markdown download: methods,
   parameters, uncertainties, flags, unranked list, §2 non-claims
   verbatim).
3. **UI:** RankingPanel in the target detail view — component table,
   flags/explanations, report download button. Frontend `tsc` +
   `vite build` green.
4. **Language rule:** generated report and ranking strings pass
   `find_unnegated_claims`; covered by `test_ranking.py` +
   `test_intervention_language.py`.
5. **Sanity check: PASSED.** Frozen DR-0012 method; 12/12 docked;
   median best affinity actives −11.57 vs. inactives −9.88 kcal/mol;
   ROC AUC 0.833 (criteria: median separation + AUC ≥ 0.65). Full
   table + caveats (size bias, n=12, covalent/cofactor context) in
   `M5-validation-report.md`.

## Verification

- Backend tests: **87 passed, 4 skipped** (opt-in live/binary) with
  pytest basetemp on a real disk. Note: with basetemp on this
  container's 512 MB tmpfs, 4 `test_ml_baseline` tests error on the
  §4 disk guard (needs 3 GB free) — an environment artifact, not a
  code failure; they pass with basetemp on disk.
- Frontend: `npm install` + `npm run build` (tsc + vite) green.
- Sanity runner: `tools/run_m5_sanity.py`; frozen set + results in
  `datasets/ranking/`.

## Not done / next

- **ASUS witness:** install branch on `E:\pocketmere`, open a target
  with docking runs, confirm the shortlist renders and the report
  downloads (steps in `asus-handoff.md` → M5). Alek's step.
- PDF export deferred (markdown ships; §5.5 allows either).
- Batch docking/screening and ligand-efficiency normalization are
  future scope (M6-adjacent), not silently included.
- Nothing pushed or merged; branch held for Alek's review.

## Addendum 2026-12-11 (post-merge)

Merged to `main` via PR #5 (merge `20e3872`), installed on the ASUS, and
witnessed by Alek 2026-12-11 ("It worked"). The "nothing pushed or
merged" line above was true when written. A support-class flaw found by
external review the same day is fixed under DR-0014; the sanity result
is unaffected (see M5-validation-report addendum).

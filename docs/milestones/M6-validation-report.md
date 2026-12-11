# M6 — Generation validation notes

**Date:** 2026-12-11 · Method frozen in DR-0013 before code.
Demo: `tools/run_m6_demo.py --dock 6 --count 12`, results in
`datasets/generation/demo_results.json` (build container, 1.5 CPU).

## What was run

Finasteride seed SMILES → `analog-enumerator 1.0.0` (seed 42, count
budget 12, time budget 30 s) → baseline ADMET (models trained in the
demo home from the frozen TDC datasets) → import CHEMBL1856 /
7BW1 (5α-reductase 2, UniProt P31213, pocket from cocrystal NDX) →
dock first 6 candidates (Vina 1.2.5, exhaustiveness 8, seed 42) →
M5 ranking + report.md label checks.

## Measured numbers

- Generation: status ok, **12 candidates from a valid pool of 27 in
  0.05 s** (1.3 s wall including import/persistence). Rejected during
  enumeration: 10 duplicate-or-seed, 2 radical, 2 sanitization.
  All 12 novel vs the (empty) library, all `is_model_output: true`,
  similarity to seed 0.67–0.87 (Morgan Tanimoto, descriptive only).
- ADMET: **12/12 ready**, four baseline endpoints each with model
  label, uncertainty, and applicability class (hERG mostly
  out_of_domain for these steroid analogs — reported, not hidden).
- Docking: **6/6 ok**, 8–9 poses each, best affinities
  −11.56, −11.099, −11.053, −11.592, −11.491, −11.627 kcal/mol,
  ~21–28 s per dock in this container.
- Ranking: all 6 support class robust, ordered by
  uncertainty-adjusted affinity; top `generated-1-5` (methyl→fluorine
  analog, best −11.491, uncertainty 0.76, adjusted −10.73). Three
  demotions of better raw scores carry written explanations.
- Label checks: all ranked candidates model output ✓, report.md
  mentions model output ✓, report language rule clean ✓.
  **DEMO PASS.**

## Honest limits

- The analogs score near finasteride's own docking range because they
  ARE finasteride with one site changed (similarity 0.67–0.87) docked
  into finasteride's own cocrystal pocket. This validates plumbing and
  label propagation, not discovery. No candidate here is evidence of
  anything biological.
- Single-site enumeration cannot leave the seed's scaffold; pool size
  is bounded by the transformation library (27 for finasteride).
  Larger exploration needs the Tier P REINVENT4 path, which is
  interface-only until hardware + a .model file exist.
- Docking affinity is a scoring-function estimate with pose-spread
  uncertainty, not measured binding; ADMET values are baseline-model
  predictions with applicability warnings. The app says so everywhere
  these numbers appear.
- Environment note: the first demo run failed at target import because
  this container's `NO_PROXY` contains bare IPv6 entries that httpx
  misparses; rerunning with `NO_PROXY=localhost,127.0.0.1` fixed it.
  Not an app bug; recorded so the next seat doesn't re-derive it.

## Addendum 2026-12-11 — DR-0014 support-label correction

The demo's 6 docked analogs each had ADMET predictions and one docking
run, so the pre-DR-0014 rule labelled them `robust`. That label was
inflated: ADMET is property evidence, not binding evidence. Under
DR-0014 they are `moderate` (single adequate run), with property
coverage reported separately. Demo conclusions (generation → ADMET →
docking → ranking, labels intact) are unchanged; only the support
labels were wrong.

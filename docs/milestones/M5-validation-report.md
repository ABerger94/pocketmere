# M5 — Ranking sanity check — validation report

**Date:** 2026-12-11 · **Method frozen in DR-0012 before results** ·
**Data:** `datasets/ranking/sanity_chembl1856.json` (frozen set) +
`datasets/ranking/sanity_results.json` (measured results) ·
**Runner:** `tools/run_m5_sanity.py`

## Question

Does the M5 ranking pipeline (Vina docking score through the DR-0012
ordering rule) separate known actives from known inactives for the first
target, 5α-reductase 2 (CHEMBL1856)?

## Method (as frozen)

ChEMBL IC50 activities for CHEMBL1856 (591 fetched), deduped by molecule
keeping median pChEMBL (molecules with pChEMBL + SMILES only). Actives:
median pChEMBL ≥ 7.5. Inactives: ≤ 5.5. Each class sorted by numeric
ChEMBL molecule id, first 6 taken — no hand-picking. Each docked into
the 7BW1 pocket (box from the NDX co-crystal ligand, as a normal dock)
with AutoDock Vina 1.2.5, exhaustiveness 8, seed 42, via the M4
pipeline. Pass criteria, frozen: (a) median best affinity of actives
lower than inactives, and (b) ROC AUC of best affinity ≥ 0.65. Every
attempt counted.

## Results — PASS

12 attempted, **12 docked ok**, 0 failures.

| Class | Molecule | Median pChEMBL | Heavy atoms | Best affinity (kcal/mol) | M5 rank |
|---|---|---|---|---|---|
| active | CHEMBL24088 | 10.05 | 36 | −13.230 | 6 |
| active | CHEMBL24191 | 7.60 | 35 | −12.255 | 1 |
| active | CHEMBL710 (finasteride) | 8.30 | 27 | −11.612 | 3 |
| active | CHEMBL24291 | 8.15 | 28 | −11.535 | 2 |
| inactive | CHEMBL116621 | 5.46 | 33 | −11.142 | 8 |
| inactive | CHEMBL118416 | 5.02 | 26 | −10.427 | 7 |
| inactive | CHEMBL138580 | 5.05 | 24 | −10.320 | 4 |
| active | CHEMBL17206 | 7.85 | 31 | −10.080 | 9 |
| active | CHEMBL14575 | 8.54 | 20 | −9.808 | 10 |
| inactive | CHEMBL25578 | 5.00 | 18 | −9.448 | 5 |
| inactive | CHEMBL118389 | 5.32 | 21 | −8.841 | 11 |
| inactive | CHEMBL24955 (bexlosteride) | 5.38 | 17 | −8.789 | 12 |

- Median best affinity: actives **−11.57** vs. inactives **−9.88**
  kcal/mol → criterion (a) met.
- ROC AUC: **0.833** → criterion (b) met (≥ 0.65).
- The top 4 by raw affinity are all actives; the bottom 3 are all
  inactives. Overlap sits in the middle, as expected.

## Honest caveats (recorded, not tuned away)

- **Size bias is visible:** actives average more heavy atoms (29.5)
  than inactives (23.2), and Vina scores reward size. Part of the
  separation may be molecular size rather than pocket complementarity.
  A ligand-efficiency-style normalization is future work, not a
  post-hoc regrade of this check.
- **M5 rank ≠ raw-affinity order**, by design: uncertainty penalties
  and support classes reorder rows (e.g. CHEMBL24088, best raw score,
  ranks 6th after its uncertainty penalty; each such row carries its
  written explanation in the ranking output). The frozen AUC criterion
  is on best affinity; the M5 top 3 are nonetheless all actives.
- **Target difficulty stands:** finasteride-class inhibition is
  mechanism-based/covalent and the enzyme is membrane-bound with an
  NADP cofactor absent from the dock. That the check passes anyway is
  evidence the score carries signal on this target; it is not evidence
  any individual score predicts measured potency.
- n = 6 + 6 is small; AUC 0.833 has wide uncertainty. Assay
  heterogeneity behind median pChEMBL is real (finasteride's median
  spans 27 activities; most others are single measurements).
- Scores are docking scores, not measured binding, and not evidence
  about any candidate in a human (design doc §2).

## Addendum 2026-12-11 — DR-0014 impact: none

External review found support class could be raised by ADMET presence
(DR-0014). This sanity run stored no ADMET predictions, so no
candidate's class or rank depended on the flawed branch. AUC 0.833 and
the recorded medians stand exactly as measured; nothing re-run, nothing
rewritten.

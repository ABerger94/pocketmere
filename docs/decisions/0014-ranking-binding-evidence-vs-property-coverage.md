# DR-0014 — Ranking: binding evidence vs property coverage

**Date:** 2026-12-11 · **Status:** implemented on `milk/ranking-evidence-fix`
(local, awaiting Alek's push/merge word)

## The flaw

M5's support class (`backend/pocketmere/ranking.py`) classified a candidate
as `robust` if it had **either** ≥2 successful docking runs **or** any ADMET
prediction:

```python
elif len(ok_runs) >= 2 or admet:
    support = "robust"
```

ADMET predictions (solubility, Caco-2, hERG, Ames) describe molecular
properties. They say nothing about binding to the target. A candidate with
one docking run plus an ADMET panel therefore carried the same
binding-support label as a candidate with replicated docking — inflating
apparent binding evidence with unrelated predictions, against Pocketmere's
own honesty rules. Found by an external ChatGPT repository review Alek
shared 2026-12-11; verified in code before fixing.

## Decision

1. **Support class is binding evidence only**, names unchanged:
   `measured` (known-ligand activity match) > `robust` (≥2 successful
   docking runs) > `moderate` (single adequate run) > `thin` (low
   exhaustiveness or <2 poses) > `unranked` (no successful run).
2. **Property coverage is a separate reported axis**: `property_coverage`
   = complete / partial / missing across the four ADMET endpoints, with
   present/missing endpoint lists. Shown in the ranking API, the UI table,
   and report.md. It is **not** an ordering input, not even a tiebreak.
3. Ordering rule otherwise unchanged: support class, then
   uncertainty-adjusted affinity; demotions still carry written
   explanations. No composite score.
4. Regression tests pin the semantics: 1 run + full ADMET ⇒ `moderate`;
   2 runs, no ADMET ⇒ `robust`; ordering unaffected by ADMET completeness.

## Impact on prior results

- M5 sanity check (DR-0012): unaffected. The sanity run stored no ADMET
  predictions, so no candidate's class depended on the flawed branch;
  recorded AUC 0.833 / medians stand as measured. (Addendum in
  `docs/milestones/M5-validation-report.md`.)
- M6 demo: generated candidates had ADMET + one docking run each, so under
  the old rule they ranked `robust`; under DR-0014 they are `moderate`.
  The demo's plumbing/label conclusions stand; its support labels were
  inflated. Recorded in `docs/milestones/M6-validation-report.md` addendum,
  not silently rewritten.
- Live ASUS shortlist (testosterone, 1 run, no ADMET): was `moderate`,
  stays `moderate`.

# DR-0012 — M5 ranking model, report format, sanity-check methodology

**Date:** 2026-12-11
**Status:** Proposed (docs-first; Alek ordered M5 on 2026-12-11)
**Context milestone:** M5
**Decider:** Milk (builder for M5), per design doc §3.4, §8, §2.

## Decision 1 — candidate identity and evidence assembly

A **candidate** is one distinct ligand docked against one target, grouped
across docking runs by identity:

- `library:<molecule_id>` — the stored molecule (descriptors, flags, and
  ADMET predictions attach directly);
- `smiles:<canonical_smiles>` — the SMILES as docked; if it exactly
  matches a library molecule's canonical SMILES, that molecule's
  descriptors/ADMET attach and the match is stated;
- `cocrystal:<code>` — PDB ligand code.

Per candidate the ranking record carries, individually (never only a
composite):

- **Predicted effect:** best (lowest) Vina affinity across successful
  runs, kcal/mol, with engine name+version and the run id that produced it.
- **Uncertainty (kcal/mol):** `pose_spread` = (worst − best affinity among
  the top run's poses), capped at 3.0; `replicate_spread` = standard
  deviation of per-run best affinities (0 with one run, stated as
  "single run — replicate spread unknown", not as zero uncertainty).
  Reported uncertainty = max(pose_spread / 2, replicate_spread). This is a
  stated heuristic for score stability, not a calibrated error bar, and
  the report says so.
- **Evidence quality / support class:**
  - `measured` — candidate matches a known ligand for this target with a
    recorded activity value (M3 `target_ligands`, matched by SMILES);
  - `robust` — ≥2 successful docking runs, or 1 run + ADMET panel present;
  - `moderate` — 1 successful run, no ADMET panel;
  - `thin` — successful run exists but exhaustiveness < 8 or only one
    pose returned;
  - `unranked` — no successful run (all failed); listed with failure
    reasons, no score invented.
- **Adverse-property flags** (each named, with value + threshold):
  predicted hERG probability ≥ 0.5, predicted Ames probability ≥ 0.5
  (M2 endpoints where higher is concerning), Lipinski violations ≥ 2,
  Veber fail. Thresholds are triage heuristics, stated wherever shown.
  Missing ADMET is reported as missing evidence, never as "no flags".

## Decision 2 — ordering rule (§3.4)

Sort by, in order:

1. support class (`measured` < `robust` < `moderate` < `thin`;
   `unranked` last, unordered among themselves by name);
2. **uncertainty-adjusted affinity** = best affinity + reported
   uncertainty (a penalty, so unstable scores sink);
3. best raw affinity, then candidate label (deterministic).

Whenever a candidate with a better raw affinity is ordered below one
with a worse raw affinity, its row carries a written `explanation`
naming the reason (support class and/or uncertainty penalty, with the
numbers). No composite score is emitted; the adjusted affinity is shown
alongside its two components, never alone.

## Decision 3 — report format

`GET /api/targets/{id}/report.md` returns a markdown document: target
identity + provenance, methods (ranking rule verbatim summary, engine,
parameters of the runs included), the ranked table with all components,
unranked candidates with reasons, adverse flags, uncertainties, and the
§2 non-claims verbatim. The generated report must pass
`disclaimers.find_unnegated_claims` (language-rule test). PDF is deferred;
markdown is the exportable format for M5 (design §5.5 allows either).

## Decision 4 — sanity-check methodology (frozen before results, §8)

**Question:** does the M5 ranking (docking score through the ordering
rule) separate known actives from known inactives for the first target,
5α-reductase 2 (CHEMBL1856)?

**Set construction (deterministic, no hand-picking):**

1. Fetch all ChEMBL activities for CHEMBL1856 with `standard_type=IC50`,
   non-null `pchembl_value`, and a canonical SMILES.
2. Dedupe by `molecule_chembl_id`, keeping the median pChEMBL per
   molecule (and that molecule's SMILES).
3. **Actives:** median pChEMBL ≥ 7.5 (≤ ~32 nM). **Inactives:** median
   pChEMBL ≤ 5.5 (≥ ~3.2 µM).
4. Sort each class by numeric ChEMBL molecule id; take the first 6 of
   each. Freeze the set (ids, SMILES, pChEMBL) in
   `datasets/ranking/sanity_chembl1856.json` before docking.
5. Dock each into the 7BW1 pocket (M4 pipeline, Vina 1.2.5 pinned
   binary, exhaustiveness 8, seed 42, box from the NDX co-crystal
   ligand, same rule as a normal dock). Every attempt counted;
   prep/dock failures reported, not dropped.
6. Rank all successfully docked candidates with the M5 ordering rule
   (support classes will mostly tie at `moderate`; ordering then rests
   on adjusted affinity, as it would for a fresh shortlist).

**Pass criteria (frozen):** both of —
(a) median best affinity of actives is lower (better) than median best
affinity of inactives; and
(b) ROC AUC of best affinity (actives positive) ≥ 0.65.
If either fails, the exit gate closes via written failure analysis
(§9), examining at minimum: covalent/mechanism-based inhibition in the
active class, NADP cofactor and membrane context absent from the dock,
assay heterogeneity behind pChEMBL, and molecular-size bias in Vina
scores (report heavy-atom counts alongside).

**Known caveat recorded in advance:** this target is expected to be
hard for classical docking (M4 record: covalent finasteride adduct).
A fail is a finding about the pipeline's limits on this target, not a
license to tune thresholds after seeing results; any follow-up check
on a non-covalent target is a new frozen method, not a regrade.

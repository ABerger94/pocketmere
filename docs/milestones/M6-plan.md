# M6 — Generation + hardening — plan

**Date:** 2026-12-11 · **Builder:** Milk (Alek's order "Build M6",
2026-12-11 12:25 EST; Claude Code subscription ended) ·
**Branch:** `milk/m6-generation` from `milk/m5-ranking-reports`
(M5 / PR #5 open, unmerged — merging is Alek's step; M6 depends on
M5 ranking, so it stacks on that branch). Local commits only;
nothing pushed; ASUS install untouched.

## Exit gate (design doc §9)

> Generation + hardening. REINVENT4 module (Tier P interface, CPU
> time budgets), performance pass, final report. *Exit:* generated
> candidates flow through property + docking + ranking with
> model-output labels intact.

## The honest constraint (DR-0013)

The ASUS is CPU-only (i7-4700HQ, 16 GB, no GPU, $0 budget — design
§4). REINVENT4 is a Tier P module (§5): the interface is defined
now, the implementation runs only where the hardware/software
exists, and **the app must work fully with REINVENT4 absent**,
reporting that absence plainly (the Vina 503 pattern, DR-0010),
never faking output.

So M6 ships two generators behind one interface:

1. **Tier L — enumerated analog generator** (`analog-enumerator`):
   RDKit single-site edits around a seed molecule (matched-molecular-
   pair-style substitutions from a fixed, named transformation
   library). This actually runs on the ASUS CPU in seconds. It is
   **not** de novo AI generation and is never labelled as such; it
   proposes close analogs of a known seed, nothing more.
2. **Tier P — REINVENT4 adapter**: config generation, subprocess
   invocation contract with timeout, output CSV parsing, provenance
   capture. If REINVENT4 is not installed/configured, the API
   returns 503 with the reason and the UI says so. No silent
   fallback to the Tier L generator under a REINVENT4 label.

## Scope

- **Data model (schema v4, additive):** `generation_runs` +
  `generation_candidates`. Every generated molecule is imported
  into the library with `source_label = model-output:<generator>`
  and a candidate row carrying generator name/version/tier, seed,
  parameters, parent (seed) SMILES, transformation applied,
  similarity to seed, and novelty vs. the pre-existing library.
  The label is permanent and survives dedupe (candidate row, not
  just the molecule row).
- **Label propagation:** molecule API, generation API, ranking
  candidates, report.md, and the UI all carry `is_model_output`
  plus generator provenance. A generated candidate can never be
  presented as a measured/known compound; support class logic is
  unchanged (measured only on a real known-ligand match, which is
  then stated alongside the model-output label).
- **Budgets (design §4):** count cap (≤100/run), wall-clock budget
  (default 30 s, ≤120 s) enforced during enumeration, deterministic
  seed, disk-space guard before writing, invalid-seed and
  empty-result handling as recorded run statuses, not crashes.
- **Flow-through:** generated candidates are ordinary library
  molecules, so ADMET (M2), docking (M4), and ranking/report (M5)
  work on them unchanged; UI panel offers per-candidate ADMET +
  dock-into-this-pocket actions inside the target detail view.
- **Hardening/performance:** batch the ranking/docking pose queries
  (kill the per-run N+1), input length/count limits on generation,
  subprocess timeout + output-size cap for REINVENT4, error taxonomy
  mirroring docking (`ok` / `partial_budget` / `empty` /
  `invalid_seed` / `unavailable` / `error`).
- **Final report:** M6 exit + validation reports, buildout log,
  ASUS handoff witness steps, honest M1–M6 state summary.

## Out of scope (recorded, not silently dropped)

- Training/fine-tuning any generative model; shipping REINVENT4
  weights; GPU anything.
- Batch virtual screening of external libraries (ZINC etc.).
- Synthesis routes — never (design §2).
- PDF report export (deferred since M5).

## Verification plan

- Backend tests: generator validity/uniqueness/reproducibility/
  budget/labels, REINVENT4-absent behaviour + fake-executable
  contract test, API endpoints, ranking/report label propagation,
  language rule.
- Frontend `tsc` + `vite build`.
- End-to-end demo in the build container if feasible: generate
  from finasteride seed → ADMET baseline → dock top candidates
  into the CHEMBL1856/7BW1 pocket (pinned Vina binary, sha256
  verified) → ranking + report with labels; measured numbers
  recorded in the validation report, caveats included.
- ASUS witness remains Alek's step (handoff doc).

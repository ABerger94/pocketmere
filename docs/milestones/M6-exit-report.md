# M6 — Generation + hardening — exit report

**Date:** 2026-12-11 · **Builder:** Milk (Alek's order "Build M6") ·
**Branch:** `milk/m6-generation` (local, unpushed, stacked on
`milk/m5-ranking-reports` / PR #5 — push/PR/install on Alek's word)

## Exit gate (design doc §9)

> Generation + hardening. REINVENT4 module (Tier P interface, CPU time
> budgets), performance pass, final report. *Exit:* generated candidates
> flow through property + docking + ranking with model-output labels
> intact.

**Met in the build environment; ASUS witness pending (Alek).**

1. **Tier L local generator (actually runs here):**
   `analog-enumerator 1.0.0` — RDKit single-site matched-molecular-pair
   style edits around a seed molecule (methyl→F/Cl/OH/ethyl/deletion,
   methoxy demethylation, aromatic CH→F/Cl/CH₃/OH/N-aza, phenol
   OH→OCH₃, hydroxyl→F, ring CH₂→O/NH, amide NH→O ester,
   halogen→methyl/deletion). This is enumerated analog generation, NOT
   de novo AI generation, and is labelled exactly that (DR-0013).
   Budgets: count ≤100 (default 24), time default 30 s ≤120 s, seeded
   reproducibility, validity filters (single fragment, no radicals,
   heavy atoms 5–80, MW 80–800), InChIKey dedupe, novelty vs library,
   Morgan Tanimoto similarity to seed reported descriptively.
2. **REINVENT4 Tier P interface:** adapter with config writer (TOML
   sampling config), subprocess contract with time-budget timeout, CSV
   output parser (5 MB / 10,000-row caps; invalid/duplicate rows
   counted, never repaired), provenance recording. Env:
   `POCKETMERE_REINVENT4` (executable; else `reinvent` on PATH) +
   `POCKETMERE_REINVENT4_MODEL` (.model file, required). Absent ⇒
   reported plainly as unavailable (503, Vina pattern), never faked or
   silently substituted. REINVENT4 is not installed here or on the ASUS;
   the contract is test-covered with a fake executable.
3. **Model-output labels intact end to end:** schema v4
   (`generation_runs`, `generation_candidates` with `model_output=1`);
   candidates imported as molecules with
   `source_label=model-output:<generator>`,
   `source_ref=generation_run:<id>`; label survives InChIKey dedupe via
   the candidate row; propagated through molecule API, GenerationPanel
   badges, RankingPanel badge, ranking API, and report.md markers +
   methods note. Language-rule test green; no synthesis instructions,
   no clinical/efficacy claims.
4. **API:** `GET /api/generation/generators`,
   `POST /api/generation/runs`, `GET /api/generation/runs[/{id}]`
   (503 unavailable, 422 invalid seed, 404 seed molecule).
5. **UI:** GenerationPanel in target detail — generator radio with tier
   and unavailable reason, seed SMILES (default finasteride),
   count/seed/time-budget controls, results table with violet
   model-output badges, per-candidate ADMET + Dock actions feeding the
   M5 ranking. Frontend `tsc` + `vite build` green (1,626 modules).
6. **Hardening/performance:** batched pose queries (`poses_for_runs`)
   replacing per-run lookups in ranking and docking list; input caps
   and budget enforcement on generation jobs; 64 MB disk-space floor
   before a generation run; run status taxonomy; invalid-seed and
   empty-result error handling.
7. **End-to-end demo PASSED** (`tools/run_m6_demo.py`,
   `datasets/generation/demo_results.json`): finasteride seed → 12
   analogs (pool 27, 0.05 s, all novel vs library, all labelled model
   output) → baseline ADMET 12/12 → CHEMBL1856/7BW1 import → 6 docked
   ok with Vina 1.2.5 (best affinities −11.05 to −11.63 kcal/mol,
   ~21–28 s each) → ranking lists all 6 as model output with demotion
   explanations; report.md mentions model output and passes the
   language rule. Numbers are hypothesis-grade docking scores, not
   measured binding. See `M6-validation-report.md`.

## Tests

Backend **101 passed, 4 skipped** (basetemp on disk; the 4 skips are
the standing environment skips). `test_generation.py` adds 14 tests:
enumerator validity/uniqueness/reproducibility/budgets/invalid
seed/empty, REINVENT4 absent + fake-executable contract + CSV parser,
persistence/labels, dedupe label survival, ranking/report flow-through
+ language rule, non-generated molecules carry no label, API + error
codes. Schema-version assertions updated v3→v4.

## M1–M6 state, honestly

- M1 molecule core + viewer, M2 property/ADMET panel, M3 target
  library, M4 Vina docking — merged to main (`8c49545`), witnessed by
  Alek on the ASUS 2026-12-11 (CHEMBL1856 import, testosterone dock
  ok, top affinity −10.306 kcal/mol).
- M5 ranking + reports — PR #5 open, mergeable, unmerged; merging is
  Alek's step, then ASUS install + witness.
- M6 generation + hardening — this branch, local only. ASUS witness
  steps in `asus-handoff.md` → M6.
- Standing limits: CPU-only ASUS (i7-4700HQ, 16 GB), $0 budget, no
  paid APIs; ADMET is a baseline random-forest with applicability
  labels; docking scores are not measured binding; the Tier L
  generator enumerates single-site analogs of a seed and cannot
  explore new scaffolds; REINVENT4 needs hardware/model files that do
  not exist here yet. Every number carries provenance and uncertainty;
  nothing in the app claims a compound works.

## Addendum 2026-12-11 (post-merge)

PR #5 (M5) and PR #6 (M6) both merged to `main` at Alek's direction
(merges `20e3872`, `8cca6f5`), installed on the ASUS, and witnessed by
Alek 2026-12-11 ("It worked") — M1–M6 exit gates closed on hardware.
One ASUS test failure that day (`test_reinvent4_fake_executable_contract`,
/bin/sh fake not executable on Windows) is fixed cross-platform on
`milk/ranking-evidence-fix`. DR-0014 also corrects the demo candidates'
support labels from `robust` to `moderate` (see M6-validation-report
addendum).

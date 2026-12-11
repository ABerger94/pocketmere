# DR-0013 — M6 generation: Tier L analog enumerator + REINVENT4 Tier P interface

**Date:** 2026-12-11
**Status:** Proposed (docs-first; Alek ordered M6 on 2026-12-11)
**Context milestone:** M6
**Decider:** Milk (builder for M6), per design doc §3.3, §4, §5, §2.

## Decision 1 — what "generation" honestly is on this hardware

Design §3.3 wants novel candidates "optimized against stated
criteria, labeled as model output"; §5 puts REINVENT4 in Tier P
(pluggable, runs where hardware exists) and requires the app to
work fully with Tier P absent. The ASUS (§4) is a 2013 CPU with no
GPU and a $0 budget. Pretending REINVENT4-class de novo generation
runs interactively there would be a false claim, so M6 splits:

- **Tier L `analog-enumerator` (ships, runs everywhere):**
  deterministic enumeration of single-site analogs of a seed
  molecule using RDKit editable-mol operations from a fixed,
  named transformation library (e.g. methyl→F/Cl/OH/ethyl/deletion,
  aromatic CH→F/Cl/CH₃/OH/N, phenol OH→OCH₃/F, ring CH₂→O/NH,
  amide NH→O). Each product records the exact transformation and
  site. This is matched-molecular-pair-style analog enumeration —
  a classical, defensible technique for exploring around a known
  ligand — and it is labelled exactly that, never "AI-designed"
  or "de novo".
- **Tier P `reinvent4` (interface only):** config writer,
  subprocess contract (argv, timeout, output cap), CSV output
  parser, provenance capture. Availability is probed
  (`POCKETMERE_REINVENT4` executable path, else `reinvent` on
  PATH); absent ⇒ `GeneratorUnavailable` ⇒ API 503 with reason,
  UI states it plainly. No output is ever synthesized in its name.

Both implement one `Generator` protocol returning
`GeneratedCandidate` records (SMILES, transformation/method note,
parent SMILES), so scoring/docking/ranking downstream is identical.

## Decision 2 — budgets, validity, novelty (frozen rules)

- **Count budget:** 1–100 candidates per run (default 24).
- **Time budget:** wall-clock, default 30 s, max 120 s, checked
  during enumeration; on expiry the run ends `partial_budget`
  with whatever valid candidates exist — recorded, not hidden.
- **Seed:** explicit integer (default 42); same seed + same seed
  molecule + same parameters ⇒ same candidate set in the same
  order (seeded shuffle of a deterministically enumerated pool,
  round-robin across transformation kinds for diversity).
- **Validity:** every product must sanitize in RDKit, parse back
  from canonical SMILES, and pass stated filters: heavy atoms
  5–80, MW 80–800 g/mol, single fragment. Rejected products are
  counted by reason in the run record.
- **Uniqueness:** deduped by InChIKey (canonical SMILES fallback)
  within the run and against the seed itself.
- **Novelty:** checked against the pre-existing library InChIKeys;
  `is_novel_vs_library` recorded per candidate. A generated
  molecule that already exists in the library keeps its original
  molecule row (dedupe) but the candidate row still carries the
  model-output label — the label cannot be laundered by dedupe.
- **Similarity:** Morgan fingerprint Tanimoto vs. seed, reported
  per candidate as a descriptive number with method named; it is
  not a quality score and ranking does not use it.

## Decision 3 — model-output labelling (permanent, propagated)

- Molecule row: `source_label = "model-output:<generator>"`,
  `source_ref = "generation_run:<id>"` (when first created by
  generation).
- `generation_candidates` row: generator name/version/tier, run
  seed + full parameters, parent SMILES, transformation,
  similarity, novelty, `model_output = 1`.
- API/UI/ranking/report: `is_model_output: true` plus a
  `generation` provenance object wherever the candidate appears.
  Report rows for generated candidates carry a
  "model output (<generator>, run <id>)" marker; the report
  methods section states generated candidates are proposals from
  the named generator, with no measured activity implied.
- Language rule (§2) applies to all new strings; tests cover the
  generation API payloads and a report containing generated
  candidates.

## Decision 4 — REINVENT4 invocation contract

- Config: a TOML file written under the data dir
  (`data/generation/reinvent4/run-<id>/config.toml`) using
  REINVENT4's documented sampling-mode shape (`run_type`,
  `device`, `[parameters]` with model file, SMILES file, output
  CSV, num smiles, temperature). Model file path comes from
  `POCKETMERE_REINVENT4_MODEL`; without it the generator is
  unavailable (a prior model is a real dependency, not a detail
  to invent).
- Invocation: `[exe, config.toml]`, subprocess with the run's
  time budget as timeout, stdout/stderr captured (truncated in
  the record), output CSV capped at 5 MB / 10,000 rows.
- Parsing: CSV with a `SMILES` column (case-insensitive); invalid
  rows counted and dropped, never repaired silently.
- The contract is tested with a fake executable script; a real
  REINVENT4 run is a Tier P witness for hardware that has it,
  recorded as not done here.

## Decision 5 — hardening in this milestone

- Ranking/docking pose loading batched into one query
  (`store.poses_for_runs`) instead of one query per run.
- Generation inputs bounded (SMILES ≤ 2,000 chars, count/time caps
  above); disk guard (`require_free_space`, 64 MB floor, §4
  pattern) before a generation run writes anything.
- Run statuses mirror docking honesty: `ok`, `partial_budget`,
  `empty`, `invalid_seed`, `unavailable`, `error` — failures are
  stored rows with reasons, not 500s (except unavailable ⇒ 503,
  matching the Vina pattern, and invalid input ⇒ 422).

# DR-0011 — M4 docking data model, reproducibility, redocking benchmark

**Date:** 2026-12-10
**Status:** Proposed (docs-first; code on Alek's sign-off)
**Context milestone:** M4
**Decider:** Claude, per design doc §5 (SQLite store, reproducible runs: seed +
params + code version + input hashes), §8 (redocking benchmark, failures
included; freeze method before results), §2 (nothing invented).

## Decision 1 — data model (schema v2 → v3, additive)

Two new tables; the generic `provenance_records` table is reused (as in M3).

**`docking_runs`** — one row per dock invocation:

| column | meaning |
|---|---|
| id | PK |
| created_at | timestamp |
| target_id, structure_id, pocket_id | FKs into the M3 target library |
| ligand_source | e.g. `library:<molecule_id>`, `cocrystal:<code>`, `smiles` |
| ligand_ref | the molecule id / code / SMILES actually docked |
| engine_name, engine_version | e.g. `vina`, `1.2.x` (+ binary sha256 in detail) |
| engine_tier | `L` or `P` |
| box_cx,box_cy,box_cz, box_sx,box_sy,box_sz | docking box (from the pocket) |
| exhaustiveness, num_modes, energy_range | Vina params |
| seed | explicit; recorded for reproducibility |
| params_json | full parameter dump (nothing implicit) |
| status | `ok` / `prep_failed` / `no_pose` / `error` / `timeout` |
| status_detail | honest failure reason when not `ok` |
| review_state | `unreviewed` (governance §5; AI never sets higher) |

**`docking_poses`** — one row per returned pose:

| column | meaning |
|---|---|
| id | PK |
| run_id | FK → docking_runs |
| mode_rank | 1 = best |
| affinity_kcal_mol | Vina score (labelled with unit, never bare) |
| rmsd_lb, rmsd_ub | Vina's own lower/upper bound vs. its top mode |
| pose_sdf_path | pose file on disk (cache dir) |
| sha256 | pose file hash |

A failed run stores a `docking_runs` row with `status != ok` and **zero** poses
— failures are first-class, never dropped (§8).

## Decision 2 — reproducibility record (§5)

Every run records: **seed** (explicit, not engine-default), the **full param
set** (`params_json`), the **code version** (as elsewhere), and **input hashes**
— receptor PDBQT hash, ligand PDBQT hash, and the Vina **binary** version +
sha256. On the same machine a re-run with the same seed + inputs reproduces the
poses bit-for-bit; across machines, to tolerance (the Vitalis golden-test
lesson). Outputs live under `E:\pocketmere\data` (cache dir per run); the
fail-loud disk guard (<3 GB) runs before writing (§4).

## Decision 3 — redocking benchmark methodology (freeze before results, §8)

**Method (frozen here, before any result is computed):**

1. For each benchmark complex: take the experimental structure, **split** the
   crystallographic ligand from the receptor, prepare each independently.
2. **Re-dock** the ligand into its own receptor, box centered on the
   crystallographic ligand (same box rule as a normal dock).
3. **Pose RMSD** = heavy-atom, symmetry-corrected RMSD between the top-ranked
   docked pose and the crystallographic pose (RDKit `GetBestRMS`, accounting for
   molecular symmetry). Report the **full distribution**, not a mean alone.
4. **Success threshold:** top-pose RMSD ≤ **2.0 Å** (the field-standard
   convention). Also report ≤ 1.0 Å and "best-of-N-modes ≤ 2.0 Å" so the number
   is not gamed by the threshold choice.
5. **Failures are in the denominator.** Every complex is one attempt; prep
   failures, no-pose, timeouts, and RMSD > 2.0 Å are all reported. Success rate =
   successes / **all attempts**, with the failures enumerated by reason.

**Failure taxonomy (reported verbatim):** `prep_failed_receptor`,
`prep_failed_ligand`, `covalent_or_cofactor` (excluded *before* docking, with
the reason), `no_pose`, `timeout`, `rmsd_above_threshold`.

**Benchmark structure set (candidate; frozen in the validation report after
M4-3 verification).** Chosen to be **non-covalent, drug-like, well-resolved**:

- **Source:** an explicitly-listed subset (~6–10) in the spirit of the **Astex
  Diverse Set** (a published, openly-cited redocking benchmark of non-covalent
  drug-like protein–ligand complexes). Exact PDB IDs are fetched in the cloud at
  M4-3; any that are covalent, non-drug-like, or unresolvable are **dropped and
  the drop recorded** — the list is not asserted, it is screened.
- **Androgen-axis anchor (keeps the first-target thread):** at least one
  non-covalent androgen-receptor ligand-binding-domain co-crystal (candidates to
  verify: AR LBD with testosterone / metribolone such as `2AM9` / `1E3G`), so
  the benchmark touches the project's first target with a *clean* (non-covalent)
  complex.
- **Explicitly excluded:** `7BW1` / finasteride (`NDX`) — 5α-reductase 2's
  inhibitor is **covalent** (mechanism-based NADP adduct). It is unusable for an
  RMSD redocking metric and is excluded *on the record* (DR-0009 noted the
  adduct). The 5αR2 pocket still supports the normal docking *workflow*; it is
  just not part of the RMSD *benchmark*.

This separates two honest claims: (a) does our Vina pipeline reproduce known
poses on complexes it *should* handle (the benchmark), and (b) can the product
dock into the first target's pocket (the workflow) — without pretending a
covalent inhibitor validates classical docking.

## Consequences

- Docking results are fully parameterised, hashed, and reproducible; failures
  are structurally impossible to hide.
- The exit evidence is an honest RMSD distribution with a stated method, a
  stated threshold, and an enumerated failure list — exactly §8.
- The first-target (androgen axis) story stays intact via a clean AR anchor,
  while the covalent-finasteride reality is stated rather than skirted.

# M4 — Docking — exit report

**Milestone:** M4 (Docking) — Vina pipeline + pose viewing.
**Exit gate (design doc §9):** *redocking benchmark (§8) reported with failures
included.*
**Status:** **met and proven in the cloud**; the ASUS-witness portion (install +
a real dock on the i7-4700HQ) is **pending Alek**, as M1/M2/M3 were. Nothing is
pushed — held for Alek's word.

---

## Exit gate: the redocking benchmark

Full method, set, and caveats in `docs/milestones/M4-validation-report.md`;
frozen set in `datasets/docking/redock_benchmark.json`. Headline, honest:

- **7 drug-like attempts** (non-covalent public co-crystals, anchored on the
  androgen receptor), AutoDock Vina 1.2.5, seed 42, exhaustiveness 8.
- **Docked 7/7; success ≤ 2.0 Å: 6/7 (85.7%)**; RMSD median **0.51 Å**.
- AR anchors: **2AM9/testosterone 0.068 Å**, **1E3G/metribolone 0.427 Å**.
- **One honest miss:** 1HVY (antifolate) at **2.80 Å** — reported, not hidden.
- **Excluded on the record:** 3PTB (benzamidine fragment); **7BW1/finasteride
  (covalent)** — invalid for an RMSD metric, stated rather than skirted.

Failures and exclusions are in the denominator — this is §8's "failures
included".

## Product workflow proven end-to-end (cloud)

Beyond the benchmark, the full product path was exercised live:

```
STEP 1 — import AR target (CHEMBL1871 + 2AM9), auto pocket
  target: Androgen receptor | pocket center [27.186, 2.704, 5.234] derived cocrystal:TES
STEP 2 — dock testosterone into the auto pocket (service -> VinaEngine)
  run status: ok | engine: vina 1.2.5 | seed 42
  box center [27.186, 2.704, 5.234] size [14.283, 17.405, 11.129]
    mode 1: -10.919 kcal/mol  sdf=yes
    mode 2:  -9.441 kcal/mol  sdf=yes
    mode 3:  -8.961 kcal/mol  sdf=yes
  receptor_notes: Template matching failed for ['A:836','A:847','A:848','A:893'] (allow_bad_res)
```

The run and its poses are persisted with the engine version, box, seed, full
parameters, and input hashes (reproducible on the same machine, §5); the
dropped-residue note is recorded honestly.

## What shipped

- **M4-0:** AutoDock Vina 1.2.5 executable pinned (`engine_manifest.json`, both
  platforms hashed; Linux verified running, Windows hash-verified); Meeko 0.8.0
  (`docking` extra). Binding has no Windows/cp313 wheel — subprocess engine.
- **M4-1:** schema v2→v3 (`docking_runs`, `docking_poses`); failures first-class.
- **M4-2:** `DockingEngine` interface + `VinaEngine` (subprocess, seed, timeout,
  pose→SDF via Meeko); RDKit+Meeko prep; sha256-verified binary resolution.
- **M4-3:** redocking benchmark harness + frozen set + validation report.
- **M4-4:** docking API (`POST /api/targets/{id}/dock`, `GET .../docking`,
  `GET /api/docking/runs/{id}`, pose-SDF endpoint; 503 when the engine binary is
  absent, honest stored failure when prep/dock fails) and a **Docking** panel
  (dock-by-SMILES form, per-run status + score table, Mol\* pose overlay).

## Exit criteria

| # | Criterion | State |
|---|-----------|-------|
| 1 | Ligand prepared, docked into a stored pocket, poses + scores + full run record persisted; reproducible (seed/params/hashes) | **Met** (end-to-end proof above) |
| 2 | Poses render in Mol\* overlaid on the receptor | **Met** (DockingPanel + MolstarPoseViewer; `npm run build` green) |
| 3 | Redocking benchmark reported with failures included | **Met** (validation report) |
| 4 | Nothing invented: failures loud, no fabricated poses/scores, scores labelled | **Met** (honest statuses; 503 for missing engine) |
| 5 | §4 budgets (CPU, $0, fail-loud disk, `E:` cache, time budget); **install + a real dock witnessed on the ASUS** | **Partial** — cloud done; **ASUS witness pending Alek** (`asus-handoff.md` → M4) |

## Tests & build

- Backend **84 passed, 3 skipped** (3 opt-in live/binary tests). New:
  `test_docking_store` (4), `test_docking_prep` (8+1), `test_docking_benchmark`
  (3+1), `test_docking_api` (4+1).
- Frontend `tsc --noEmit` + `vite build` green.

## Commits (branch `claude/fervent-darwin-gtzrs9`, local — unpushed)

`c5602c9` docs-first · `7f4b61c` M4-0 · `01980b8` M4-1 · `0db28ca` M4-2 ·
`3c836eb` M4-3 · (this) M4-4.

## Open / carried forward

- **Criterion 5 ASUS witness** — Alek installs the engine + `.[docking]`, imports
  a target, and docks one ligand (steps in `asus-handoff.md` → M4).
- **Push** — held; awaiting Alek's explicit "push".

# M4 — Docking — milestone plan

**Status:** Proposed (docs-first; code on Alek's sign-off).
**Design doc:** §3.4 / §5 module 4 (Docking), §8 (validation), §4 (budgets), §2 (honesty).

## Goal

> **Docking** — AutoDock Vina locally (Tier L): prepare receptor/ligand, dock,
> view poses in Mol\*, record scores with full parameters. DiffDock behind the
> same interface (Tier P). (§3.4)

Dock a ligand into a target pocket (from the M3 target library), store every
pose with its score and the full run parameters + provenance, and view poses
overlaid on the receptor in Mol\*. The docking engine sits behind an interface
so Tier P engines (DiffDock) can slot in later without touching callers.

## Exit gate (design doc §9)

> **M4 — Docking.** Vina pipeline + pose viewing. *Exit:* redocking benchmark
> (§8) reported with failures included.

Concretely, M4 is done when:

1. A ligand is prepared, docked into a stored pocket with AutoDock Vina, and the
   resulting poses + Vina affinities (kcal/mol) are persisted with the full run
   record (engine + version, box, seed, exhaustiveness, all parameters, input
   hashes) — reproducible bit-for-bit on the same machine (§5).
2. Poses render in Mol\* overlaid on the receptor.
3. A **redocking benchmark** (§8) runs over an explicitly-listed set of
   non-covalent, drug-like co-crystal complexes: for each, extract the
   crystallographic ligand, re-dock it into its own receptor, and report the
   **pose-RMSD distribution — including every failure** (prep failures, no pose,
   RMSD above threshold). No cherry-picking; the denominator is every attempt.
4. Nothing invented: a docking run that fails fails loudly and is recorded as a
   failure; no fabricated poses or scores; every number carries engine+params.
5. Within §4 budgets: CPU-only, $0, fail-loud disk guard, cache/outputs under
   `E:\pocketmere\data`; per-dock time budget with progress/cancel; **install +
   a real dock witnessed on the ASUS** (Alek, as M1/M2/M3).

## Pre-flight findings (verified live, 2026-12-10) — these shape the DRs

- **`vina` PyPI binding is unusable here.** No `win_amd64` wheel and no `cp313`
  wheel exist in *any* released version (checked the full PyPI release index):
  Linux-only, cp38–cp312. It cannot `pip install` on the ASUS (Windows) **or**
  in our cloud container (cp313). → Engine must be the **AutoDock Vina
  standalone executable invoked as a subprocess** (Apache-2.0). See **DR-0010**.
- **Meeko 0.8.0** (ligand/receptor → PDBQT prep) is a pure-python
  `py3-none-any` wheel — installs on Windows cp313 fine. **License LGPL-2.1** —
  a copyleft flag (cf. §7). Fine for personal use (no distribution); any public
  release reopens §7. Recorded, not silently accepted. See **DR-0010**.
- **Honest benchmark caveat:** the M3 first structure (7BW1) binds `NDX`, a
  **covalent** NADP–dihydrofinasteride adduct — finasteride is a mechanism-based
  (covalent) inhibitor, so it is **unsuitable as an RMSD redocking benchmark**.
  The redocking set must be non-covalent, drug-like complexes chosen on purpose.
  See **DR-0011** and open question Q1.

## Approach (decision records)

- **DR-0010** — docking engine (Vina executable via subprocess; the no-wheel
  blocker and its evidence), preparation toolchain (Meeko; RDKit for ligand 3D +
  protonation), the Tier-L/Tier-P `DockingEngine` interface, dependency pins +
  Windows/cloud install story, and license verification (§7).
- **DR-0011** — docking data model (new `docking_runs`, `docking_poses` tables +
  provenance), reproducibility record (seed/params/code version/input hashes),
  and the **redocking benchmark methodology**: the explicit structure list, the
  RMSD definition + success threshold, and the failure taxonomy.

## Work breakdown (each step: tests green, buildout log updated, commit per step)

0. **Pre-flight finish (FIRST).** Confirm the Vina executable can be obtained
   and run in the cloud to prove the pipeline: request allowlist for the GitHub
   release host(s) if needed (Alek approves, as with RCSB/pytorch); download the
   Linux Vina binary, verify `vina --version` runs; `pip install meeko` and
   confirm it imports with our RDKit. Pin exact versions only after they run.
1. **Data model + store (M4-1).** Schema v2→v3 migration adding `docking_runs`
   and `docking_poses`; provenance on every run; offline read path. Tests.
2. **Prep + engine (M4-2).** Ligand prep (RDKit 3D embed + protonation → Meeko
   PDBQT), receptor prep (Meeko), and the `DockingEngine` interface with a
   `VinaEngine` subprocess backend; deterministic seed; time budget + cancel.
   Tests (prep is unit-testable; a tiny real dock behind a marker).
3. **Redocking benchmark (M4-3).** Harness over the DR-0011 structure list:
   extract crystal ligand, redock, compute pose RMSD, tabulate incl. failures;
   write `docs/milestones/M4-validation-report.md` (frozen method before
   results, §8). This is the exit evidence.
4. **API + UI (M4-4).** Endpoints: start a dock (into a stored pocket), read
   runs/poses, serve a pose file; a Docking panel with the Mol\* pose viewer
   (receptor + ranked poses + scores + full parameters). Then M4 exit report +
   ASUS handoff M4 section.

## Open questions for Alek

- **Q1 — redocking benchmark set.** Finasteride/5αR2 is covalent (unusable for
  RMSD). **Recommendation:** a small, explicitly-listed set of ~6–10
  non-covalent, drug-like public co-crystal complexes for the RMSD distribution
  (field-standard, disease-agnostic — Astex-Diverse-style), **anchored** with at
  least one androgen-axis non-covalent complex (androgen receptor has clean
  co-crystals) to keep the first-target thread. Exact PDB IDs listed in DR-0011
  and frozen before results. OK, or do you want a specific target/set?
- **Q2 — per-dock CPU time budget.** Vina on the i7-4700HQ: **recommendation**
  exhaustiveness 8 (Vina default), a default per-ligand wall-clock cap (e.g.
  5 min) with progress + cancel, surfaced in the UI. Raise/lower?
- **Q3 — Tier-P scope now.** **Recommendation:** define the `DockingEngine`
  interface so DiffDock fits later, but ship **only** the Vina backend in M4
  (design doc: "app must work fully with Tier P absent"). Defer DiffDock. OK?

Absent a reply, I proceed on the recommendations (the M2/M3 pattern), recording
each as a flagged assumption so you can override.

## Risks

- **Receptor prep fidelity on CPU/local** is the usual docking pitfall
  (protonation, flexible residues, metals/cofactors). Mitigation: Meeko defaults,
  documented protonation at pH 7.4, flagged as an assumption; redocking benchmark
  measures whether prep+dock actually reproduces known poses, honestly.
- **Vina executable provenance** — pin the exact release + record its sha256,
  same fetch-once/hash discipline as M3 structures.
- **Covalent / cofactor targets** (our first target!) are genuinely hard for
  classical docking; the benchmark will say so rather than hide it.

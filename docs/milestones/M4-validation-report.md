# M4 — Docking — redocking validation report

**Milestone:** M4 (Docking). **Design doc §8 / §9:** redocking benchmark reported
**with failures included**. **Date:** 2026-12-10. **Engine:** AutoDock Vina 1.2.5
(executable, DR-0010). **Where:** Linux cloud container (the ASUS witness runs
the same pipeline; DR-0001).

> This is a **method-validation** report: does the Vina pipeline reproduce known
> crystallographic poses on complexes it *should* handle? It is not a claim that
> any molecule treats any disease (§2). Vina affinities are scores, not
> measured binding.

## Method (frozen before results, §8)

For each complex: split the crystallographic ligand from its receptor; prepare
the receptor (Meeko, gasteiger charges, incomplete residues dropped via
`--allow_bad_res`, single altloc `A`); re-dock a **freshly 3D-embedded** copy of
the ligand (RDKit ETKDG from the RCSB SMILES — *not* started from the crystal
pose) into a box centred on the crystal ligand (+6 Å); compute the **top-pose**
symmetry-corrected heavy-atom **RMSD** (RDKit `GetBestRMS`) against the crystal
coordinates. **Success = RMSD ≤ 2.0 Å** (field-standard). Parameters: Vina
exhaustiveness 8, num_modes 9, energy_range 3.0, **seed 42**.

**Every attempt is counted.** Prep failures, no-pose, timeouts, and RMSD above
threshold are all in the denominator. The frozen set is
`datasets/docking/redock_benchmark.json`.

## Set

Non-covalent, drug-like public co-crystals, **anchored on the androgen receptor**
(the project's first target, §11). Ligand codes pinned for reproducibility.

## Results

| PDB | Ligand | Target | RMSD (Å) | Vina (kcal/mol) | Outcome |
|-----|--------|--------|---------:|----------------:|---------|
| 2AM9 | TES | Androgen receptor + testosterone *(anchor)* | **0.068** | −10.88 | ✅ ≤2 Å |
| 1E3G | R18 | Androgen receptor + metribolone *(anchor)* | **0.427** | −10.45 | ✅ ≤2 Å |
| 1UNL | RRC | CDK5/p25 + roscovitine analogue | **0.493** | −8.72 | ✅ ≤2 Å |
| 1STP | BTN | Streptavidin + biotin | **0.511** | −7.37 | ✅ ≤2 Å |
| 4COX | IMN | COX-2 + indomethacin | **1.045** | −10.07 | ✅ ≤2 Å |
| 1OYT | FSN | Thrombin + inhibitor | **1.166** | −9.52 | ✅ ≤2 Å |
| 1HVY | D16 | Thymidylate synthase + antifolate | **2.803** | −9.57 | ❌ > 2 Å |

**Summary (7 drug-like attempts):** docked ok **7/7**; success ≤ 2 Å **6/7 =
85.7%**; RMSD min **0.068**, median **0.511**, max **2.803 Å**.

### The honest miss

- **1HVY (D16, thymidylate synthase): 2.80 Å — over threshold.** A larger (32
  heavy-atom), flexible antifolate; the top pose by Vina score is not the
  crystallographic one. Reported as a failure, not hidden. Lower-ranked modes
  were not counted (top-pose metric, as frozen).

### Excluded on the record (not failures)

- **3PTB (BEN, benzamidine):** a 9-heavy-atom **fragment**, below the 10-atom
  drug-likeness screen. Excluded before docking, recorded.
- **7BW1 (NDX, 5α-reductase 2 / finasteride):** **covalent** mechanism-based
  NADP–dihydrofinasteride adduct — invalid for an RMSD redocking metric.
  Excluded on the record (DR-0009/DR-0011). The 5αR2 pocket still supports the
  normal docking *workflow*; it is simply not part of the RMSD *benchmark*.

## Honest caveats (§2 / §8)

- **Prep fidelity.** Incomplete crystal side chains are dropped (`--allow_bad_res`)
  and one altloc chosen; where a dropped residue borders the pocket this can
  shift a result. The receptor-prep note records which residues were dropped per
  run. The benchmark measures the net effect rather than assuming it away.
- **Protonation (A-8).** Ligands carry their RCSB formal-charge state + explicit
  Hs, **not** pKa-based protonation at a target pH. This can matter for
  ionisable ligands.
- **Top-pose metric.** Success is the #1-ranked pose only; "best-of-N" would
  score higher and is deliberately *not* used here.
- **Reproducibility.** Seed 42 fixed; on the same machine a re-run reproduces
  these poses. Across machines, to tolerance (the Vina build + CPU can perturb
  the search).

## Verdict

The Vina pipeline reproduces known non-covalent drug-like poses well (median
0.51 Å; both androgen-axis anchors < 0.5 Å), with one honest sub-threshold miss
on a flexible antifolate — reported, not hidden. **M4 exit gate (§9) met:** a
redocking benchmark, with failures and exclusions stated, on real public
structures, reproducible from the frozen set.

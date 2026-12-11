# Pocketmere

Local-first molecular modeling for drug-discovery **hypotheses**. Given a
molecule, compute its structure, descriptors, predicted properties,
and predicted binding — with every number carrying its provenance and uncertainty.

> **Pocketmere is a hypothesis machine, not an evidence machine.** It generates
> and prioritizes candidate molecules for experimental follow-up. It does not
> diagnose, does not recommend treatment, does not predict individual outcomes,
> and does not claim that any candidate is an effective therapy or a cure for any
> disease. Predicted values are model estimates with stated uncertainty, not
> measured facts.

See [`docs/design-doc.md`](docs/design-doc.md) for the full spec and
[`docs/milestones/`](docs/milestones/) for per-milestone plans, validation,
and exit reports. Decision records live in [`docs/decisions/`](docs/decisions/); open
blockers and assumptions in
[`docs/assumptions-and-blockers.md`](docs/assumptions-and-blockers.md).

## Status — M1–M6 complete on `main` (merged 2026-12-11, witnessed on ASUS)

All six design milestones are implemented, merged to `main`
(`8cca6f5`), installed on the ASUS target machine, and witnessed by Alek
2026-12-11. Scientific validation is preliminary — see honest limits below
and the per-milestone validation reports.

- **M1 Molecule core** — SQLite project store (molecules / runs /
  predictions / provenance); RDKit import by SMILES / name / MOL block;
  descriptors (MW, logP, TPSA, rotatable bonds, HBD/HBA, Lipinski + Veber
  flags); 2D SVG; 3D conformer; Mol* viewer.
- **M2 Property prediction** — ADMET panel (solubility, Caco-2, hERG,
  Ames) with model labels, uncertainty, applicability-domain reporting,
  frozen TDC evaluation datasets. Baseline models are trained and live on
  the ASUS; the optional Chemprop backend is **not installed** there.
- **M3 Target library** — ChEMBL target import (known ligands + measured
  activity), PDB structures, pocket definition, local caching.
- **M4 Docking** — AutoDock Vina 1.2.5, receptor/ligand prep, pose
  storage, failed runs kept visible. Redocking benchmark: 6/7 complexes
  within 2 Å (median RMSD 0.511 Å) — preliminary, small set.
- **M5 Ranking + reports** — evidence-aware shortlist: binding-support
  class, uncertainty-adjusted affinity, adverse-property flags, written
  demotion explanations, markdown report with methods + non-claims.
  No composite score. Sanity check on CHEMBL1856: AUC 0.833 (n=12,
  size bias noted). Binding support and ADMET property coverage are
  separate axes (DR-0014).
- **M6 Generation + hardening** — Tier L RDKit analog enumerator
  (single-site substitutions around a seed; scaffold-bound, labelled
  model output end to end) and a REINVENT4 Tier P adapter interface.
  REINVENT4 itself is **not installed** — no executable/model on the ASUS;
  the app reports it unavailable plainly rather than faking output.

Stack: FastAPI backend on localhost; React + Tailwind + Vite + Mol*
frontend. Backend tests: 104 passed, 4 skipped (2026-12-11).

### Honest limits

Hypothesis-grade throughout: docking scores and ADMET predictions are
ranking signals with stated uncertainty, not measured binding or safety.
Validation sets are small (7 redocking complexes, 12-molecule ranking
sanity check). The analog enumerator cannot leave the seed scaffold.
Nothing here is a claim that any candidate works in a human.

## Install (ASUS target: Windows, Python 3.13 or 3.12, on the E: drive)

```powershell
# From E:\pocketmere
py -3.13 -m venv .venv
.\.venv\Scripts\activate
pip install -e ".[dev,ml,targets,docking]"  # platform-correct wheels, no compiler
pocketmere doctor            # self-check: RDKit + a descriptor calc + DB + disk
```

Then build the frontend and launch (see [`docs/asus-handoff.md`](docs/asus-handoff.md)):

```powershell
cd frontend
npm install
npm run build
cd ..
pocketmere serve             # http://127.0.0.1:8765  (local only)
```

## Develop / test

```bash
pip install -e ".[dev]"
pytest                       # backend
cd frontend && npm install && npm run build   # frontend typecheck + build
```

## Constraints that shape everything

CPU-only (no GPU), 16 GB RAM, $0 budget (no paid APIs/tools), app + venv + data
on the `E:` drive only. See design doc §4.

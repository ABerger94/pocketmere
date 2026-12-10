# Pocketmere

Local-first molecular modeling for drug-discovery **hypotheses**. Given a
molecule, compute its structure, descriptors, and (later) predicted properties
and binding — with every number carrying its provenance and uncertainty.

> **Pocketmere is a hypothesis machine, not an evidence machine.** It generates
> and prioritizes candidate molecules for experimental follow-up. It does not
> diagnose, does not recommend treatment, does not predict individual outcomes,
> and does not claim that any candidate is an effective therapy or a cure for any
> disease. Predicted values are model estimates with stated uncertainty, not
> measured facts.

See [`docs/design-doc.md`](docs/design-doc.md) for the full spec and
[`docs/milestones/M1-plan.md`](docs/milestones/M1-plan.md) for the current
milestone. Decision records live in [`docs/decisions/`](docs/decisions/); open
blockers and assumptions in
[`docs/assumptions-and-blockers.md`](docs/assumptions-and-blockers.md).

## Status — M1 (molecule core + viewer)

- SQLite project store (molecules / runs / predictions / provenance).
- RDKit import by SMILES / built-in name / MOL block; descriptors (MW, logP,
  TPSA, rotatable bonds, HBD/HBA, Lipinski + Veber flags); 2D SVG; 3D conformer.
- FastAPI backend on localhost; React + Tailwind + Vite + Mol* frontend.

## Install (ASUS target: Windows, Python 3.13 or 3.12, on the E: drive)

```powershell
# From E:\pocketmere
py -3.13 -m venv .venv
.\.venv\Scripts\activate
pip install -e ".[dev]"      # resolves platform-correct wheels (no compiler needed)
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

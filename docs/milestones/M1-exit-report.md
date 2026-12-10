# M1 — Exit Report

**Date:** 2026-12-10
**Branch:** `claude/fervent-darwin-gtzrs9` (4 commits: docs → backend → frontend → chore)
**Not pushed. No PR. Nothing merged.** (design doc §10; awaiting Alek's word.)

## Exit gate — criterion by criterion

| # | Exit criterion (§9) | Status | Evidence |
|---|---|---|---|
| 1 | Load aspirin + one ChEMBL drug | ✅ met (cloud) | aspirin (name + SMILES) and caffeine/CHEMBL113 (SMILES + name) imported via API and UI |
| 2 | View 2D | ✅ met (cloud) | RDKit SVG endpoint + `Structure2D`; screenshots |
| 3 | View 3D | ✅ met (cloud) | Mol* rendered a real WebGL canvas (596×636) for both; screenshots |
| 4 | Descriptors match RDKit reference values | ✅ met (cloud) | `test_descriptors_golden.py` green; aspirin MW 180.159, logP 1.3101, TPSA 63.6 |
| 5 | Every number labelled (§5.2) + language rule (§2) | ✅ met (cloud) | pydantic requires labels; `test_intervention_language.py` green; UI shows model+version+unit |
| 6 | Runs from a fresh shell / **install verified on the ASUS** | ⛔ **B-1 open** | de-risked in cloud (below); only Alek can witness on the ASUS |

**M1 is functionally complete and verified in the cloud. The single open item is
B-1** — the ASUS install + fresh-shell run, which the protocol assigns to Alek
as the witness. Runbook: `docs/asus-handoff.md`.

## What shipped

- **Backend** (`backend/pocketmere/`, editable install): RDKit service (parse
  SMILES/name/MOL block, labelled descriptor panel, Lipinski/Veber, 2D SVG,
  seeded ETKDGv3 3D), SQLite provenance-first store (molecules/runs/predictions/
  provenance), FastAPI on localhost, `pocketmere` CLI (`serve`, `doctor`).
- **Frontend** (`frontend/`): mobile-first React/TS/Tailwind/Vite workspace,
  Mol* 3D, RDKit 2D, labelled descriptor panel, verbatim non-claims banner.
- **Docs**: spec in-repo, M1 plan, DR-0001..0004, assumptions/blockers,
  buildout log, ASUS handoff, this report.
- **Tests**: 28 pytest green; `tsc --noEmit` + `vite build` green.

## Evidence index

- `docs/evidence/m1-aspirin-desktop.png`, `m1-caffeine-desktop.png`,
  `m1-aspirin-mobile.png` — running app, 2D + 3D + labelled descriptors + banner.
- Golden descriptor values frozen in `backend/tests/test_descriptors_golden.py`.
- Windows-wheel proof for every compiled dep recorded in DR-0003.

## How the honesty rules (§2) are enforced in M1

- **Structural labelling:** a `DescriptorItem` cannot exist without model, version,
  unit; the UI prints `computed · RDKit <ver> · deterministic`.
- **Language rule:** sentence-scoped checker; `test_intervention_language.py`
  scans the app's own authored strings (banner, route docs). Clinical-claim words
  appear only inside negations.
- **No guessed structures:** unknown names are rejected (422) pointing to M3,
  never resolved to a plausible-but-wrong molecule.
- **Flags, not verdicts:** Lipinski/Veber shown as individual checks.

## Open blockers / assumptions carried into M2

- **B-1** (open): ASUS install + fresh-shell witness. Hand-off ready.
- **A-1** (ASUS Python version), **A-2** (offline name resolution is seed-only
  until M3), **A-3** (caffeine as the ChEMBL drug), **A-4** (project home on E:),
  **A-5** (disk check via `shutil.disk_usage`, not WMI). See
  `docs/assumptions-and-blockers.md`.

## What M2 needs from Alek

1. **Close B-1 first** — run `docs/asus-handoff.md` on the ASUS and confirm the
   gate (especially that the Intel HD 4600 renders the Mol* 3D view). M2 should
   not start on an unwitnessed M1.
2. **ADMET model choice & disk budget (§4):** M2 adds Chemprop/DeepChem
   pretrained ADMET models (Tier L). These download model weights — the first
   time the §4 "check free space before download, fail loudly" path actually
   fires. With C: at ~6.5 GB free, confirm the model cache goes under
   `E:\pocketmere\data` and tell me a disk ceiling you want enforced.
2a. Whether to pin a specific pretrained checkpoint set or train-free inference
    only (no silent training on TDC — §6/§8).
3. **Frozen TDC splits (§8):** M2's exit gate is "frozen TDC held-out evaluation
   reported, whatever the numbers say." Confirm the TDC ADMET endpoints to start
   with (solubility, permeability, hERG, Ames were named in §5.2).
4. **Nothing is pushed.** Say the word if you want this branch pushed to
   `origin` and/or a PR opened for review.

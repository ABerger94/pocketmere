# M1 — Molecule core + viewer — Milestone Plan

**Date opened:** 2026-12-10
**Branch:** `claude/fervent-darwin-gtzrs9` (single campaign branch)
**Design doc:** `docs/design-doc.md` §9 (M1 definition), §5 (architecture/modules).

## Goal

Stand up the smallest honest slice of Pocketmere: a local project store, RDKit
molecule import with descriptors, and a mobile-first React shell that shows a
molecule in **2D and 3D** — every number carrying its provenance. No ADMET
prediction, no targets, no docking (M2+).

## Exit gate (from §9, made concrete)

> Load aspirin + one ChEMBL drug, view 2D/3D, descriptors match RDKit reference
> values; install verified on the ASUS.

Concretely, M1 is done when:

1. **Import works** for aspirin (`CC(=O)Oc1ccccc1C(=O)O`) and one known ChEMBL
   drug — **caffeine** (CHEMBL113, `CN1C=NC2=C1C(=O)N(C(=O)N2C)C`) — by SMILES,
   by built-in name, and by MOL block.
2. **2D view** renders from RDKit SVG for both.
3. **3D view** renders both in Mol* from an RDKit ETKDG conformer (MOL block).
4. **Descriptors match RDKit reference values** — frozen golden test
   (`test_descriptors_golden.py`) passes: MW, logP, TPSA, rotatable bonds,
   Lipinski (HBD/HBA/MW/logP) and Veber (rotB/TPSA) flags.
5. **Every number is labeled** — API responses and UI carry model+version+unit;
   the language-rule test (`test_intervention_language.py`) is green.
6. **Runs from a fresh shell** — `pip install -e .` then one launch command
   starts backend+frontend on localhost.
   - **Cloud (this session):** proven via pytest, `vite build`, and a
     headless-Chromium screenshot.
   - **ASUS:** handed off to Alek via `docs/asus-handoff.md` → **blocker B-1**
     until he witnesses it. (See DR-0001.)

## Work breakdown

1. **Docs-first (this commit).** design-doc in repo, M1 plan, DR-0001..0004,
   assumptions/blockers, buildout log. *No app code yet.*
2. **Backend.** `pyproject.toml` (editable install, `pocketmere` CLI) →
   `config.py` (paths, disk check) → `provenance.py` (hashing) →
   `store.py` (SQLite schema + repo) → `chem.py` (RDKit service) →
   `disclaimers.py` (§2 non-claims) → `models.py` (pydantic) → `app.py` (FastAPI).
   Tests alongside each. `pytest` green.
3. **Frontend.** Vite+React+TS+Tailwind, mobile-first; descriptor panel with
   provenance labels; 2D SVG pane; Mol* 3D pane; built static assets served by
   FastAPI in prod, Vite proxy in dev. `tsc` + `vite build` green.
4. **Exit-gate evidence + report.** End-to-end load of both molecules;
   screenshots; buildout log updated; handoff runbook; report to Alek.

## Honesty rules applied in M1 (hard requirements, §2)

- Hypothesis-tool framing only; the verbatim non-claims string is shown in the
  UI footer and exported with any output.
- Banned clinical terms ("treatment", "therapy", "effective", "cure") appear in
  app-authored strings only inside explicit negations — enforced by test.
- No descriptor or future prediction is ever shown without model + version +
  unit + (where applicable) uncertainty.

## Explicitly out of scope for M1 (named so they aren't silently assumed)

- ADMET property prediction (Chemprop/DeepChem) → M2.
- Name→structure resolution via PubChem (Tier A) → M3. M1 resolves only a small
  built-in seed name table offline; unknown names return a clear
  "offline name resolution is M3" error, never a guessed structure (A-2).
- ChEMBL/PDB import, targets, pockets → M3. The CHEMBL IDs shown in M1 are
  static provenance labels on seed molecules, not live fetches.
- Docking, ranking, generation → M4–M6.
- Review-level UI (governance) → M3 (schema reserved now, DR-0004).

## CPU / resource budget (§4)

M1 compute is trivial on the i7-4700HQ: descriptor calc and a single ETKDG
embed are sub-second per small molecule. No heavy model is loaded. Memory stays
in the tens of MB. Nothing in M1 downloads a dataset or model, so the §4
"check disk before download" path is implemented (`config.require_free_space`)
but not exercised until M2.

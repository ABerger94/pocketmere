# DR-0010 — M4 docking engine, preparation toolchain, interface, licenses

**Date:** 2026-12-10
**Status:** Proposed (docs-first; code on Alek's sign-off)
**Context milestone:** M4
**Decider:** Claude, per design doc §3.4 (Vina, Tier L; DiffDock Tier P), §4
(CPU-only, $0, Windows/E:, fail-loud), §7 (verify licenses before code ships),
§2 (nothing invented, full parameters).

## Decision 1 — docking engine: the AutoDock Vina **executable**, via subprocess

Not the `vina` Python binding. **Verified live 2026-12-10** against the full
PyPI release index for `vina`:

- Latest `vina` 1.2.7 ships **only** `manylinux`/`musllinux` `x86_64` wheels for
  **cp38–cp312**.
- Across **every** released version there is **no `win_amd64` wheel and no
  `cp313` wheel** (search for `win`/`cp313` in all release files → NONE).

Consequence: the binding cannot `pip install` on the **ASUS (Windows)** at all,
nor in our **cloud container (cp313)**. Building it from the sdist needs a C++
toolchain + Boost + the SWIG stack — not a $0, reliable, cross-platform path on
a 2013 Windows laptop.

**Therefore:** invoke the **AutoDock Vina standalone executable** as a
subprocess behind our own interface.

- Windows (ASUS): the official `vina_*.exe` release binary on E:.
- Cloud (proving the pipeline): the official Linux `vina_*` release binary.
- Same CLI contract both places, so the "Claude proves in cloud / Alek witnesses
  on ASUS" split (DR-0001) holds with an identical invocation.
- The binary is **fetched once, pinned by version, and its sha256 recorded**
  (same provenance discipline as M3 structure files); never silently
  re-downloaded. Obtaining it may need a GitHub release host on the allowlist —
  requested at M4 step 0 (Alek approves, as with RCSB/pytorch).

This is a deliberate deviation from the design doc's implicit "Vina Python
package" reading, forced by the wheel reality and justified here (§5 lets Claude
make the framework call in the milestone doc).

## Decision 2 — preparation toolchain: Meeko + RDKit, **no Open Babel**

Vina consumes PDBQT (atom types + partial charges). Preparation:

- **Ligand:** RDKit for 3D embedding (ETKDG) + protonation at a documented pH
  (default 7.4, flagged assumption), then **Meeko** writes the ligand PDBQT and
  maps poses back to SDF for display/RMSD.
- **Receptor:** **Meeko** receptor prep (`mk_prepare_receptor`) from the cached
  mmCIF/PDB; protonation documented; cofactors/metals handled explicitly or the
  run is flagged (band-reporting, §8).
- **No Open Babel.** Design doc §7 flags Open Babel as GPL-2 (copyleft); Meeko +
  RDKit cover prep without it, so it is **not** a dependency.

**Meeko 0.8.0** is a pure-python `py3-none-any` wheel (verified on PyPI) — it
installs on Windows cp313 and in the cloud identically; it builds on our pinned
RDKit 2026.9.2.

## Decision 3 — the `DockingEngine` interface (Tier L now, Tier P later)

One interface, so callers never know which engine ran:

```
prepare_receptor(structure_file, pocket) -> ReceptorInput (+ provenance)
prepare_ligand(mol / smiles)             -> LigandInput    (+ provenance)
dock(receptor, ligand, box, params)      -> [Pose(affinity, coords, rank), ...]
name / version / tier                    -> for the run record
```

- **`VinaEngine`** (Tier L) — subprocess over the pinned Vina executable; the
  **only** backend shipped in M4.
- **DiffDock / others** (Tier P) — the interface is defined now; no
  implementation in M4. The app must work fully with Tier P absent (§3.3).

## Dependency pins (confirmed installable before code is written, M4 step 0)

Added as a new optional extra so the base install stays lean (same pattern as
`ml`/`chemprop`/`targets`):

| Package | Pin | Wheel reality | Role |
|---|---|---|---|
| meeko | `==0.8.0` | `py3-none-any` (cross-platform) | receptor/ligand → PDBQT, pose → SDF |
| (RDKit) | reuse `==2026.9.2` | base dep | 3D embed, protonation, RMSD |
| AutoDock Vina | executable, pinned release + sha256 | not pip; official binary | docking |

`pyproject` extra `docking = ["meeko==0.8.0"]`; a `requirements-docking.lock.txt`
frozen after the install is verified. The Vina binary is **not** a pip dep —
it's fetched + hashed like a data asset and its version + sha256 recorded in the
run provenance.

## Decision 4 — license verification (§7, verified 2026-12-10)

| Component | License (verified) | Distribution stance |
|---|---|---|
| AutoDock Vina | **Apache-2.0** (PyPI metadata + project) | permissive; fine |
| Meeko | **LGPL-2.1** (PyPI classifier `LGPLv2+`) | **copyleft flag.** Fine for **personal use** (no distribution). Any public release reopens §7 — Alek decides; options then: keep Meeko as a separate process, or replace it. Recorded, not silently accepted. |
| RDKit | BSD-3 (prior DRs) | fine |
| Open Babel | GPL-2 | **not used** (Decision 2) |

Personal-use-only is the design doc's default assumption (§7); under it there is
no distribution and LGPL/Apache obligations do not bite. This DR records the
Meeko LGPL flag so a future distribution decision is informed, not surprised.

## Consequences

- Docking works CPU-only, $0, on Windows and in the cloud via one subprocess
  contract.
- One more fetched-and-hashed asset (the Vina binary) and possibly one allowlist
  host (GitHub releases) — both handled with the existing provenance/approval
  patterns.
- A clean seam for Tier-P engines later.
- Meeko LGPL is a known, recorded distribution flag, not a landmine.

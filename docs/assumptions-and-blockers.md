# Assumptions & Blockers Ledger

Per design doc §10: *"gaps become recorded assumptions/blockers, never invented
numbers."* Append-only; each item keeps its id for cross-reference.

## Blockers (work that cannot be closed here)

### B-2 — TDC ADMET data acquisition without PyTDC  ✅ RESOLVED
- **Milestone:** M2 (DR-0006, DR-0007).
- **Status:** **RESOLVED 2026-12-10.** Fetched via `tools/acquire_tdc.py` in an
  isolated Python 3.11 venv (PyTDC 0.4.1), frozen to `datasets/tdc/<endpoint>/`
  (train/valid/test.csv + hashed split.json). Row counts: solubility
  7187/798/1997, caco2 656/72/182, herg 471/52/132, ames 5239/582/1457 (1.3 MB
  total). Required allowing `dataverse.harvard.edu` on the Cloud1 environment
  (Alek approved). The app has no PyTDC dependency.
- **Why:** PyTDC 1.1.15 pins `rdkit<2024.3.1` and `numpy<2.0.0`, conflicting with
  the ASUS-witnessed M1 pins (RDKit 2026.9.3, numpy 2.5.5), and drags a
  Windows-hostile mega-dep tree (cellxgene-census, tiledbsoma, transformers).
- **Plan:** fetch the 4 ADMET sets with TDC's official benchmark split in an
  isolated env (older Python), freeze to `data/tdc/<endpoint>/{train,valid,test}.csv`
  + `split.json` (hashes), commit. The app never imports `tdc`.

### B-1 — "Install verified on the ASUS" / "runs from a fresh shell on the ASUS"  ✅ RESOLVED
- **Milestone:** M1 exit gate (§9).
- **Status:** **RESOLVED 2026-12-10** — Alek ran it on the ASUS and confirmed it
  works; PR #1 merged to `main`. The full M1 exit gate is met.
- **Why:** M1 is authored in a Linux cloud container; no `E:` drive, no Windows,
  no ASUS attached to this session (DR-0001).
- **What is already de-risked here (as of M1 close, 2026-12-10):** RDKit 2026.9.3
  + numpy 2.5.5 + pydantic_core 2.50.5 all have `cp313 win_amd64` wheels
  (DR-0003) → the install is a download, not a compile. 28 pytest green,
  `tsc --noEmit` + `vite build` green, full app screenshotted running (cloud),
  Mol* 3D confirmed rendering in headless Chromium. The only thing unproven is
  the Windows/ASUS run itself.
- **Close it by:** following `docs/asus-handoff.md` — create `E:\pocketmere\.venv`,
  `pip install -e .`, `pytest`, launch, load aspirin + caffeine, confirm 2D+3D.
  Alek is the witness (§10).

## Assumptions (reasonable defaults, flagged for Alek to confirm/override)

### A-1 — ASUS Python version
- Assuming CPython **3.13** (or 3.12) on the ASUS, to match the verified wheels
  (DR-0003). If Alek's ASUS has a different Python, the lockfile versions may not
  all have matching wheels; the handoff notes this.

### A-2 — Offline name resolution is a seed table only (M1)
- "Import by name" (§5.1) needs a name→structure service. The only $0 route is
  PubChem (Tier A), which is M3. For M1, a small built-in dictionary resolves a
  handful of well-known names (aspirin, caffeine, ibuprofen, paracetamol,
  finasteride, …). Unknown names return an explicit error pointing to M3 — never
  a guessed structure. This keeps §2 honesty intact.

### A-3 — "ChEMBL drug" for the exit gate = caffeine (CHEMBL113)
- The exit gate says "one ChEMBL drug". Caffeine is a real ChEMBL entry with a
  stable, unambiguous SMILES and is trivial to hand-verify. Its `CHEMBL113` id is
  stored as a **static provenance label**, not fetched live (live ChEMBL is M3).
  Finasteride (CHEMBL710) is also seeded to foreshadow the §11 first target
  (androgen receptor / 5α-reductase).

### A-4 — Project data home
- Code derives all paths from a project root: env var `POCKETMERE_HOME`, else
  `E:\pocketmere` on Windows / `~/.pocketmere` elsewhere. On the ASUS this
  resolves to the `E:` drive per §4. The SQLite db and any future caches live
  under `<home>/data`. No path is hard-coded.

### A-5 — Disk free-space check uses `shutil.disk_usage`
- §4 forbids WMI/`Get-PSDrive` (broken on the ASUS). `shutil.disk_usage` calls
  `GetDiskFreeSpaceEx` on Windows (not WMI), so the §4 "check free space before
  any download, fail loudly" rule is satisfied without WMI. Not exercised in M1
  (no downloads); wired and unit-tested for M2.

### A-6 — Chemprop is stack-compatible (unlike PyTDC)  ⚠ CORRECTED (M2-4)
- Original claim: "Chemprop 2.3.1 leaves `rdkit`/`numpy` unpinned, coexists with
  the M1 pins." **This was wrong.** At install, Chemprop pulls
  `cuik_molmaker_pin==2026.9.2`, which **hard-pins `rdkit==2026.09.2`** — forcing
  a downgrade from M1's 2026.9.3. Resolution: base rdkit pin unified to 2026.9.2;
  descriptor golden values unchanged (41 tests green). `numpy` does stay at
  2.5.5. torch 2.15.0 (CPU) and scikit-learn 1.10.0 cp313 Windows wheels confirmed.
  See DR-0003 + DR-0006 addenda. Chemprop remains viable on the ASUS.

### A-7 — Two Chemprop sub-deps on Windows  ✅ RESOLVED
- `descriptastorus 2.8.0` (pure-python `py3-none-any`) and `cuik_molmaker_pin
  2026.9.2` (`py313 win_amd64` wheel) both install on Windows cp313 with no
  compiler. Chemprop is viable on the ASUS.

### A-8 — Docking receptor/ligand prep defaults (M4)  ⚠ CORRECTED (M4-2)
- Meeko defaults for PDBQT prep; ligand 3D via RDKit ETKDG. **Protonation:** the
  ligand carries its given formal-charge state with explicit Hs added (RDKit
  `AddHs`) — **not** pKa-based protonation at a target pH (an earlier draft of
  this assumption said "pH 7.4"; that was aspirational and is corrected here to
  what the code does). Receptor prep drops incomplete-side-chain residues
  (`--allow_bad_res`) and picks a single altloc; dropped residues are recorded
  in the run (`receptor_notes`). The redocking benchmark measures whether these
  defaults actually reproduce known poses, so the assumption is tested, not
  trusted. See DR-0010/DR-0011 and `M4-validation-report.md`.

### A-9 — Docking engine = Vina **executable**, not the pip binding (M4)
- Forced, not chosen: the `vina` PyPI package has **no Windows and no cp313
  wheel in any version** (verified 2026-12-10). The Vina standalone executable
  is invoked as a subprocess instead (Apache-2.0), pinned by release + sha256.
  See DR-0010 and B-5.

## Open blockers

### B-5 — AutoDock Vina binary must be obtained (not pip)  ✅ RESOLVED (M4-0)
- The `vina` Python binding cannot install on the ASUS (Windows) or the cloud
  (cp313) — no matching wheel exists (DR-0010, verified). The docking engine is
  the **official Vina 1.2.5 executable** run as a subprocess. **M4-0
  (2026-12-10):** the GitHub release host needed **no allowlist** — assets pass
  through the general HTTPS proxy. Fetched + hashed both platform binaries and
  ran the Linux one:
  - `vina_1.2.5_linux_x86_64` sha256 `fa0126a2…60cb` — `vina --version` →
    *AutoDock Vina v1.2.5* in the cloud.
  - `vina_1.2.5_win.exe` sha256 `b5a23b22…b38f` — PE32+ x86-64, hash verified in
    the cloud; **execution is the ASUS witness** (Alek).
  Pins recorded in `backend/pocketmere/docking/engine_manifest.json`.

### B-6 — Meeko is LGPL-2.1 (distribution flag, not a blocker for personal use)  ⏳ OPEN (informational)
- Meeko (prep) is **LGPL-2.1** (verified). Fine under the design doc's
  personal-use-only default (no distribution). Any **public release** reopens §7:
  keep Meeko as a separate process or replace it — **Alek's decision at
  distribution time**, recorded now so it is not a surprise. See DR-0010.

## Resolved

- **B-3** (2026-12-10) — M2 witnessed by Alek on the ASUS ("it works on my
  laptop"). ADMET property panel installs and runs on the 2013 i7-4700HQ. M2
  exit gate fully met.

- **B-1** (2026-12-10) — M1 install + fresh-shell run witnessed by Alek on the
  ASUS; PR #1 merged. M1 exit gate fully met.
- **B-2** (2026-12-10) — TDC ADMET data acquired in an isolated env and vendored
  as frozen, hashed CSVs (`datasets/tdc/`); app has no PyTDC dependency (DR-0006).
- **A-7** (2026-12-10) — `descriptastorus 2.8.0` + `cuik_molmaker_pin 2026.9.2`
  both install from Windows cp313 wheels (no compiler). See the A-6 correction
  above for the rdkit-pin consequence.

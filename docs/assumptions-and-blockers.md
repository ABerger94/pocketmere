# Assumptions & Blockers Ledger

Per design doc §10: *"gaps become recorded assumptions/blockers, never invented
numbers."* Append-only; each item keeps its id for cross-reference.

## Blockers (work that cannot be closed here)

### B-1 — "Install verified on the ASUS" / "runs from a fresh shell on the ASUS"
- **Milestone:** M1 exit gate (§9).
- **Status:** OPEN — can only be closed by Alek on the ASUS.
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

## Resolved

_(none yet)_

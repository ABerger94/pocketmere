# ASUS Handoff — close the M1 exit gate (blocker B-1)

Everything in M1 was authored and verified in a Linux cloud container. The one
exit-gate criterion that only you can witness is **"runs from a fresh shell on
the ASUS"** (design doc §9/§10). This runbook closes it. It is a download +
run — no compiler needed (all compiled deps have Windows wheels, DR-0003).

Target: Windows 11, Python **3.13** (or 3.12), everything on the **E:** drive
(never C:). Est. time: ~10–20 min, mostly the npm install.

## 0. Prereqs (one-time)

- Python 3.13 (or 3.12) on PATH: `py -3.13 --version`.
- Node.js (18+) + npm: `node --version`.
- The repo at `E:\pocketmere` (clone or copy; it must live on E:).

## 1. Backend venv on E: (editable install, Vitalis pattern)

```powershell
cd E:\pocketmere
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

Expected: a clean install pulling prebuilt wheels (rdkit, numpy, pydantic_core
are `cp313 win_amd64`). If pip tries to *compile* anything, stop — that means a
Python version without a matching wheel (see A-1); switch to 3.13/3.12.

## 2. Self-check (no server)

```powershell
pocketmere doctor
```

Expected (values should match these exactly except disk free):

```
RDKit        : 2026.09.3
Aspirin MW   : 180.159 g/mol (expected ~180.159)
Database     : OK (E:\pocketmere\data\pocketmere.db)
RESULT       : OK
```

## 3. Backend tests (the golden descriptor gate)

```powershell
pytest
```

Expected: **28 passed**. The golden test
(`backend/tests/test_descriptors_golden.py`) asserts aspirin + caffeine
descriptors match the frozen RDKit reference values. If any golden value differs
on the ASUS, that is a real finding — tell me; do not edit the goldens.

## 4. Frontend build

```powershell
cd E:\pocketmere\frontend
npm install
npm run build        # tsc --noEmit then vite build -> frontend\dist
cd ..
```

Check free space on E: first if it's tight — `npm install` pulls Mol* and its
deps (a few hundred MB under `node_modules`). The built `dist` is small.

## 5. Launch and witness the exit gate

```powershell
pocketmere serve      # http://127.0.0.1:8765  (local only)
```

Open `http://127.0.0.1:8765` in your browser and confirm:

1. **Import aspirin** (it's the default: kind "Name", value "aspirin" -> Import).
   - 2D structure draws; 3D conformer appears in the Mol* viewer (drag to rotate).
   - Descriptors show MW 180.159 g/mol, logP 1.3101, TPSA 63.6 Å², each labelled
     "RDKit 2026.09.3". Lipinski + Veber both pass.
2. **Import caffeine** (kind "SMILES", value `CN1C=NC2=C1C(=O)N(C(=O)N2C)C`, or
   just the "caffeine" name chip). Formula C8H10N4O2, MW 194.194. 2D + 3D render.
3. The **honest-boundary banner** is visible at the bottom.

If all three hold, **B-1 is closed** and the M1 exit gate is met on the ASUS.

## Notes / gotchas

- **Intel HD 4600 + Mol*:** Mol* uses WebGL; the integrated GPU handles small
  molecules fine. If 3D shows "3D view unavailable" but 2D + descriptors work,
  the app is still functional — tell me the browser/WebGL message and we'll sort
  the viewer separately (it is isolated from the rest of the app by design).
- **SmartScreen / PowerShell execution policy** may block `Activate.ps1`. If so:
  `Set-ExecutionPolicy -Scope Process RemoteSigned` for that shell, or use
  `.\.venv\Scripts\activate.bat` from cmd.
- **Nothing here pushes or merges.** This is local witnessing only (design §10).

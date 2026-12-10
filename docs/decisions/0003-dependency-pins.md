# DR-0003 — RDKit and backend dependency pins

**Date:** 2026-12-10
**Status:** Accepted
**Context milestone:** M1
**Decider:** Claude, per design doc §4 ("pin versions that install cleanly on this machine and verify the install before writing code against them").

## What was verified (measured, not remembered)

Installed into `./.venv` (Python 3.13.18) in the cloud authoring container and
exercised before any code was written against them:

- `import rdkit` → **2026.09.3**.
- Descriptors computed for aspirin and caffeine (MW, logP, TPSA, rotatable
  bonds, HBD, HBA) — values frozen as golden tests in
  `backend/tests/test_descriptors_golden.py`.
- 3D conformer embedding via `ETKDGv3` succeeded (conformer id 0).
- 2D depiction via `rdMolDraw2D.MolDraw2DSVG` produced valid SVG.

## Windows-wheel verification (the ASUS can install without a compiler)

The ASUS target is Windows + CPU-only with no build toolchain assumed. For each
dependency carrying compiled code, I confirmed a `cp313 win_amd64` wheel exists
on PyPI by running
`pip download --no-deps --only-binary=:all: --platform win_amd64 --python-version 3.13 --implementation cp --abi cp313 <pkg>==<ver>`:

| Package | Pinned version | Windows wheel present (cp313 win_amd64) |
|---|---|---|
| rdkit | 2026.9.3 | ✅ `rdkit-2026.9.3-cp313-cp313-win_amd64.whl` (25.5 MB) |
| numpy | 2.5.5 | ✅ `numpy-2.5.5-cp313-cp313-win_amd64.whl` (12.6 MB) |
| pydantic_core | 2.50.5 | ✅ `pydantic_core-2.50.5-cp313-cp313-win_amd64.whl` (2.0 MB) |
| fastapi | 0.166.0 | ✅ pure-Python (`py3-none-any`) |
| starlette | 1.10.0 | ✅ pure-Python |
| uvicorn | 0.56.0 | ✅ pure-Python |
| pydantic | 2.14.4 | ✅ pure-Python |
| httpx | 0.29.0 | ✅ pure-Python |
| pytest | 9.2.0 | ✅ pure-Python |

So a from-scratch `pip install` on the ASUS needs **no C/C++ compiler** — every
binary dependency resolves to a prebuilt Windows wheel. (Verification was done
from Linux; it inspects PyPI's wheel index, which is platform-independent. The
actual on-ASUS install remains blocker **B-1** — a download, not a build.)

## Direct dependency pins

```
rdkit==2026.9.3
fastapi==0.166.0
uvicorn[standard]==0.56.0
pydantic==2.14.4
httpx==0.29.0        # test client / future Tier-A API calls
pytest==9.2.0        # dev/test only
```

Pillow 13.0.0 is present (RDKit pulls it) but **not** used for rendering — M1
depiction is RDKit SVG, which needs no raster library.

A full transitive lock is committed at `backend/requirements.lock.txt` (output
of `pip freeze`), so the ASUS install is reproducible to the exact versions
verified here.

## Python version guidance for the ASUS

Built and verified on **CPython 3.13**. RDKit 2026.9.3 ships wheels for
cp310–cp313 on `win_amd64`; **3.13 or 3.12** are both safe on the ASUS. This is
recorded as assumption **A-1** (exact ASUS Python version is Alek's to set when
creating `E:\pocketmere\.venv`). Avoid 3.14+ until a matching RDKit wheel is
confirmed.

## Re-pin policy

These pins are frozen for M1. Bumping any of them reopens this record and
re-runs the golden descriptor tests (values must not drift) plus the
Windows-wheel check.

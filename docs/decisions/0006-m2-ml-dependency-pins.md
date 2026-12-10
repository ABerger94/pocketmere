# DR-0006 — M2 ML dependency pins, and why PyTDC is NOT a dependency

**Date:** 2026-12-10
**Status:** Accepted
**Context milestone:** M2
**Decider:** Claude, per design doc §4 (verify installs before building) + §8 (frozen TDC splits).

## Pre-flight findings (measured 2026-12-10, cloud venv, Python 3.13.18)

### Compatible — M2 runtime `ml` extra

| Package | Version | Windows wheel (cp313) | Notes |
|---|---|---|---|
| torch | 2.15.0 | ✅ `cp313 win_amd64` (126.7 MB) | PyPI's **Windows** torch is the **CPU** build — no CUDA, no compiler. Matches §4 (CPU-only). |
| chemprop | 2.3.1 | ✅ pure-python (`py3-none-any`) | `Requires-Python <3.15,>=3.11`; **rdkit and numpy UNPINNED** → coexists with M1's RDKit 2026.9.3 / numpy 2.5.5. `torch>=2.1`. |
| scikit-learn | 1.10.0 | ✅ `cp313 win_amd64` (8.6 MB) | Baseline backend (RDKit fingerprint + RF/ridge) and metrics. |

Chemprop's own extra deps (`lightning`, `astartes[molecules]`, `ConfigArgParse`,
`rich`, `scipy`, `descriptastorus`, `cuik_molmaker_pin`, `myerson`) are mostly
pure-Python. **Two are unverified on Windows cp313 and must be checked at the
very first M2 build step (A-7):** `descriptastorus` and `cuik_molmaker_pin`. If
either needs a compiler or lacks a Windows wheel, the baseline backend (torch-free)
still delivers a labelled M2 and we escalate the Chemprop gap to Alek rather than
inventing a workaround.

### INCOMPATIBLE — PyTDC must not enter the Pocketmere environment

`PyTDC==1.1.15` declares:

```
rdkit<2024.3.1,>=2023.9.5      # CONFLICTS with M1 rdkit==2026.9.3 (ASUS-witnessed)
numpy<2.0.0,>=1.26.4          # CONFLICTS with M1 numpy==2.5.5; numpy 1.26 has no cp313 wheel -> source build
cellxgene-census==1.15.0      # single-cell genomics mega-dep
tiledbsoma<2.0.0,>=1.7.2      # heavy native dep, dubious on Windows/CPU
transformers, accelerate, datasets, evaluate, gget   # LLM/omics stack we do not need
```

Installing PyTDC into Pocketmere's venv would **downgrade RDKit and break the
M1 install Alek just witnessed on the ASUS**, and on Python 3.13 it forces a
numpy-1.26 source compile (no compiler on the ASUS — §4). PyTDC pulls a large,
Windows-hostile dependency tree solely to download ADMET CSV files. Verified by
a failed install in an isolated probe venv (scikit-learn fell back to a Cython
source build; `import tdc` never succeeded).

**Decision:** Pocketmere has **no dependency on PyTDC**. The TDC ADMET datasets
are obtained in an **isolated, one-time acquisition step** and vendored as
**frozen, hashed CSVs** under `data/tdc/` with provenance (DR-0007). The app
reads those frozen files; it never imports `tdc`.

## `ml` extra (added to pyproject.toml in the M2 code phase, not in docs-first)

```toml
[project.optional-dependencies]
ml = [
    "torch==2.15.0",
    "chemprop==2.3.1",
    "scikit-learn==1.10.0",
]
```

The M1 install stays lean (no torch): the `ml` extra is opt-in, and the baseline
backend needs only scikit-learn (already light). Exact transitive pins
(`lightning`, `descriptastorus`, `cuik_molmaker_pin`, …) are frozen into
`backend/requirements-ml.lock.txt` **after** a verified install + CPU smoke test
at M2 build start — not guessed here.

## Open items this creates

- **A-7** — verify `descriptastorus` + `cuik_molmaker_pin` install from wheels on
  Windows cp313 (first M2 build step).
- **B-2** — TDC data acquisition path (isolated env / older Python) chosen and
  executed; frozen CSVs + split hashes committed (DR-0007).

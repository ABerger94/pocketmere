# DR-0001 — Authoring environment (cloud) vs. the ASUS witness

**Date:** 2026-12-10
**Status:** Accepted
**Context milestone:** M1
**Decider of record:** Alek (constraints §4, §10); documented by Claude.

## Context

The design doc §4 fixes the *runtime* target as Alek's ASUS laptop: Windows 11,
Intel i7-4700HQ (CPU-only, no usable GPU), 16 GB RAM, app + venv + data on the
`E:` drive (C: has ~6.5–7.6 GB free and must never hold models/datasets/venvs),
$0 budget, per-project `.venv` with an editable install.

M1 is being authored in a **Claude Code cloud container**, which is **not** the
ASUS:

| Property | This cloud container (measured 2026-12-10) | ASUS target (per §4) |
|---|---|---|
| OS | Linux (x86_64, kernel 6.18) | Windows 11 |
| Python | 3.13.18 | per-project `.venv`, version TBD by Alek (3.12 or 3.13 — see DR-0003) |
| Node | 22.23.5 | TBD on ASUS |
| GPU | none (same as ASUS, by luck) | none |
| RAM | ~15 GB | 16 GB |
| Disk | 60 GB free on `/` | `E:` drive, check free space before downloads |
| App home | `/home/user/pocketmere` | `E:\pocketmere\` |

No `E:` drive, no Windows, and no ASUS machine is attached to this session.

## The honest problem

The M1 exit gate (design doc §9) ends with **"install verified on the ASUS"**
and the execution protocol (§10) is explicit:

> A receipt (tests green, PR open) is not a witness — Alek running it on the ASUS is.

Therefore Claude **cannot** close the full exit gate from the cloud. Claiming a
green "runs on the ASUS" check from a Linux container would be an invented
number, which §10 forbids.

## Decision

Split the work along the line the design doc already draws:

1. **Claude authors cross-platform code in the cloud.** Everything in M1 is
   platform-neutral by construction:
   - Backend: Python + RDKit + FastAPI. RDKit, numpy, FastAPI, uvicorn, pydantic
     all ship Windows wheels (DR-0003 verifies the RDKit wheel specifically).
   - Frontend: React + TypeScript + Vite + Tailwind + Mol* — pure JS/TS, OS-neutral.
   - No POSIX-only syscalls, no hard-coded `/` or `E:\` paths in code: all paths
     are derived with `pathlib` from a configurable project root (DR-0004).
   - Disk free-space checks use `shutil.disk_usage` (on Windows this calls
     `GetDiskFreeSpaceEx`, **not** WMI/`Get-PSDrive`), satisfying the §4 "never
     WMI" rule on the ASUS.

2. **Claude proves everything provable in the cloud** and labels it as such:
   - RDKit imports and computes descriptors; values frozen as golden tests.
   - The pinned RDKit version is confirmed to have a `cp313 win_amd64` wheel
     (DR-0003) — evidence the pin will install on the ASUS without a compiler.
   - `pytest` green; `tsc` + `vite build` green; a headless-Chromium screenshot
     of the running app.

3. **Alek is the witness for the ASUS-only criterion.** The handoff (a short
   runbook, `docs/asus-handoff.md`) lets Alek create `E:\pocketmere\.venv`,
   `pip install -e .`, run the tests, and launch the app from a fresh shell.
   Until he does, the "runs from a fresh shell on the ASUS" criterion is an
   **open blocker (B-1)**, tracked in `docs/assumptions-and-blockers.md`, not a
   passed check.

## Consequences

- M1 can be fully built and almost fully verified without the ASUS.
- The one irreducibly ASUS-bound criterion is isolated, named, and handed off
  with a reproducible runbook — no invented green checks.
- If Alek prefers, a future session can attach the ASUS over Remote Control and
  Claude can run the handoff there directly; that does not change any code.

## Alternatives considered

- **Build directly on the ASUS now** (via Remote Control attach): rejected for
  M1 because no machine is attached to this session and the design doc assigns
  the on-laptop *witness* role to Alek explicitly. Left available as an option.
- **Claim the exit gate met from the cloud:** rejected — violates §10.

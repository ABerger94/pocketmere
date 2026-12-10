# Pocketmere — Buildout Log

Chronological record of what was built, in what order, with what evidence.
Updated per logical step (design doc §10).

---

## 2026-12-10 — M1 kickoff

**Environment established (measured).** Authoring in a Claude Code **Linux cloud
container**, not the ASUS (DR-0001). Python 3.13.18, Node 22.23.5, 60 GB free,
~15 GB RAM. Repo on branch `claude/fervent-darwin-gtzrs9`, remote
`ABerger94/pocketmere` (no push without Alek's word).

**§4 pre-build install verification (done before writing code).**
- Created `./.venv`, installed RDKit + FastAPI stack.
- `import rdkit` → **2026.09.3**. Descriptors, ETKDGv3 3D embed, and 2D SVG all
  verified for aspirin + caffeine.
- Confirmed `cp313 win_amd64` wheels exist for every compiled dep (rdkit, numpy,
  pydantic_core) → ASUS install needs no compiler (DR-0003).

**Commit 1 — docs-first (this commit).**
- `docs/design-doc.md` — authoritative spec committed into the repo.
- `docs/milestones/M1-plan.md` — concrete exit gate + work breakdown.
- `docs/decisions/0001..0004` — authoring-vs-ASUS witness, FastAPI, dep pins,
  SQLite store.
- `docs/assumptions-and-blockers.md` — B-1 (ASUS witness) + A-1..A-5.
- `docs/buildout-log.md` — this file.
- *No application code in this commit* (docs-first rule, §10).

**Commit 2 — backend (store + RDKit service + FastAPI).**
- `pyproject.toml` — editable install (`pip install -e .`), `pocketmere` CLI,
  pins from DR-0003, package under `backend/pocketmere`.
- `config.py` — project-home/path resolution, `shutil.disk_usage` free-space
  check (no WMI), `code_version()` (git short hash) for run reproducibility.
- `provenance.py` — sha256 input/param hashing.
- `disclaimers.py` — verbatim §2 non-claims + sentence-scoped language-rule checker.
- `seeds.py` — offline name→SMILES seed table (A-2), static ChEMBL labels.
- `chem.py` — RDKit parse (SMILES/name/molblock), labelled descriptor panel,
  Lipinski/Veber flags, 2D SVG, ETKDGv3 3D MOL block (seeded).
- `store.py` — SQLite schema (molecules/runs/predictions/provenance + meta),
  InChIKey dedupe, provenance trail.
- `service.py` — parse→descriptors→persist orchestration (HTTP-free).
- `models.py` — pydantic schemas (labels structurally required).
- `app.py` — FastAPI: health, disclaimer, seeds, molecules CRUD, /svg, /mol3d;
  serves built frontend if present; binds localhost in `cli.py`.
- `backend/requirements.lock.txt` — transitive lock (uvloop marked POSIX-only).

**Evidence (cloud):**
- `pocketmere doctor` → RESULT OK; aspirin MW 180.159 g/mol.
- `pytest` → **28 passed** (golden descriptors for aspirin+caffeine, chem,
  store/service dedupe + provenance, full API, language rule).

**Two bugs found and fixed by the tests before commit:**
1. Shared SQLite connection across FastAPI's threadpool → `check_same_thread=False`.
2. Language checker split multi-word negation cues into tokens ("is"/"a"),
   wrongly negating everything → rewrote as sentence-scoped negation.

_Next: frontend (React/Tailwind/Vite/TS + Mol* + 2D panel), build-verify + screenshot._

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

_Next: backend (store + RDKit service + FastAPI), tests green._

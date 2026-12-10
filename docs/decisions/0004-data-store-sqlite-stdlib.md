# DR-0004 — Data store: SQLite via stdlib `sqlite3` (no ORM)

**Date:** 2026-12-10
**Status:** Accepted
**Context milestone:** M1
**Decider:** Claude, per design doc §5 ("SQLite project store (same pattern as Neural Nexus)").

## Decision

Use **SQLite** through Python's **stdlib `sqlite3`** module, with hand-written
SQL and a thin repository layer. No ORM (no SQLAlchemy/SQLModel) in M1.

## Rationale

- **Zero install, zero service, $0.** `sqlite3` is in the stdlib — nothing extra
  to install on the ASUS, no server process, matches "local-first" (§4/§5).
- **One file on E:.** The whole project store is a single `pocketmere.db` file
  under the project data dir on `E:` — easy to back up, move, or delete; no data
  on C: (§4 disk rule).
- **Provenance is the hard requirement, and raw SQL makes it explicit.** §5 says
  *every prediction row stores model+version, input hash, parameters, timestamp,
  uncertainty, evidence refs* and §5.2 says *no unlabeled numbers anywhere*. A
  hand-written schema with `NOT NULL` provenance columns enforces this at the
  storage layer; an ORM would hide it behind model classes and make "forgot to
  set provenance" a silent default. Explicit SQL keeps the receipts visible.
- **Reproducibility.** §5 wants runs reproducible with recorded seed/params/
  code-version/input-hashes. A `runs` table with those columns, written in plain
  SQL, is auditable at a glance.
- **Small surface.** M1 touches four tables; an ORM's weight isn't justified yet.

## Schema (M1)

Four tables, foreign-keyed, with provenance first-class:

- **`molecules`** — identity + cached cheminformatics:
  `id, created_at, name, input_kind (smiles|name|molblock), input_value,
  input_hash (sha256), canonical_smiles, inchikey, formula, descriptors_json,
  source_label, source_ref`.
  `inchikey` is unique → re-importing the same structure returns the existing row
  (dedupe), while the raw `input_value`/`input_hash` of each import attempt is
  still recorded for provenance.
- **`runs`** — one row per computation (descriptor calc, future predictions/
  docking): `id, created_at, kind, code_version, rdkit_version, params_json,
  seed, status, molecule_id`.
- **`predictions`** — every produced number, never bare:
  `id, run_id, molecule_id, endpoint, value, unit, model_name, model_version,
  uncertainty, uncertainty_kind, evidence_refs_json, created_at`.
  (M1 populates descriptor-type rows; ADMET predictions arrive in M2 through the
  same table, so "every number labeled" is enforced uniformly from the start.)
- **`provenance_records`** — append-only audit trail:
  `id, created_at, entity_type, entity_id, action, input_hash, detail_json`.

`PRAGMA foreign_keys = ON`; `PRAGMA journal_mode = WAL` for safe concurrent
read while writing. Schema version tracked in a `meta` table for forward
migrations.

## Governance hook (deferred, but reserved now)

Design doc §5 mandates three review levels (unreviewed / technically reviewed /
biologically reviewed, the last human-only). M1 does not build the review UI,
but every table carries enough identity (content via `input_hash`/`inchikey`) to
pin a hash-bound review later without a migration that rewrites rows. Reviews
themselves land with the target library (M3) where human-reviewable claims first
appear.

## Consequences

- If relational complexity grows (M3 target/ligand/bioactivity graph), revisit
  for a light query helper — but still likely stdlib SQL, not a full ORM.

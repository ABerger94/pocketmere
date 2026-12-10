# DR-0008 — M3 target-library data model + offline cache

**Date:** 2026-12-10
**Status:** Proposed (docs-first; code on Alek's sign-off)
**Context milestone:** M3
**Decider:** Claude, per design doc §5 (SQLite project store, provenance-first),
§4 (offline-from-cache, E: drive), §2 (nothing invented).

## Decision

Extend the existing stdlib-`sqlite3` store (M1 schema v1: `molecules`, `runs`,
`predictions`, `provenance_records`, `meta`) with four target-side tables, via a
forward-only migration to **schema v2**. Raw structure/data files are cached on
disk; the DB holds metadata + provenance and points at the cached files by
relative path.

### New tables (v2)

```
targets
  id, chembl_target_id, uniprot_accession, pref_name, organism,
  target_type, review_state ('unreviewed'|'technically_reviewed'|'biologically_reviewed'),
  created_at
target_structures
  id, target_id -> targets.id, source ('PDB'|'AlphaFold'), source_id (e.g. '7BW1'),
  file_format ('mmcif'|'pdb'), cache_path (relative to data dir), sha256,
  title, resolution, method, retrieved_at
target_ligands
  id, target_id -> targets.id, chembl_molecule_id, smiles, pref_name,
  activity_type (e.g. 'IC50'), activity_value, activity_unit, assay_chembl_id,
  is_cocrystal (bool), pdb_ligand_code, retrieved_at
pockets
  id, target_id -> targets.id, structure_id -> target_structures.id,
  kind ('ligand_box'|'residue_set'|'manual_box'),
  definition_json (box center+size OR residue list OR both),
  derived_from (e.g. 'cocrystal:TES' or 'manual'), created_at
```

- Every row that comes from an external source carries `source` / `source_id` /
  `retrieved_at` / `sha256` (for files) so provenance travels with the data.
- `provenance_records` (already generic: `entity_type`, `entity_id`, `action`,
  `input_hash`, `detail_json`) is **reused** for targets/structures/ligands/
  pockets — no new provenance machinery. Every import writes a provenance row.
- `review_state` defaults to `unreviewed`: imports only *propose* (Vitalis rule,
  §5). AI never sets `biologically_reviewed`.

### On-disk cache layout (under `config.data_dir()`, i.e. `E:\pocketmere\data`)

```
data/targets/<uniprot_or_chembl_id>/
    chembl_target.json           # raw ChEMBL target record
    ligands.json                 # raw ChEMBL activities (known ligands)
    structures/<PDBID>.cif        # raw structure file (as fetched)
    structures/<PDBID>.meta.json  # RCSB metadata (title, resolution, ligands)
    import.json                  # manifest: what was fetched, when, hashes
```

The DB is rebuildable from this cache; the cache is the source of truth for
offline use. `data/` is gitignored (same as models in M2) — only code and the
frozen *schema* travel in git, never fetched third-party structure files.

### Offline-first read path

Reads never touch the network. A fetch is an explicit import action; once the
files are cached and the DB rows exist, viewing/selecting a pocket works with the
network off. A cache miss during an offline action fails loudly ("not in cache;
import requires network") — it never silently fabricates or partially renders.

### Migration

`SCHEMA_VERSION = 2`. `init_db` applies the v2 `CREATE TABLE IF NOT EXISTS`
statements (additive; M1/M2 rows untouched) and bumps `meta`. No destructive
change; existing M1/M2 databases upgrade in place on first open.

## Alternatives considered

- **One big `entities` table / JSON blob store** — rejected; loses the typed,
  queryable provenance the design doc requires and makes M4/M5 joins awkward.
- **A second database file for targets** — rejected; one project = one SQLite
  file (M1 pattern), and M4 docking runs must join targets↔molecules↔predictions.
- **Store structure files as BLOBs in SQLite** — rejected; multi-MB mmCIF files
  belong on disk (Mol* streams a file; keeps the DB small and the cache
  inspectable).

## Consequences

- M4 docking attaches to `pockets` + `target_structures` by id; M5 ranking joins
  `target_ligands` (known actives/inactives) for the §8 sanity check.
- Adding a disease area = importing more targets through this same path (the
  "disease areas are data, not code" ruling), no schema change.

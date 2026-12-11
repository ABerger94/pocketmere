"""SQLite project store (design doc §5, DR-0004).

stdlib ``sqlite3`` only, hand-written SQL, provenance first-class. Four tables:
molecules, runs, predictions, provenance_records — plus a ``meta`` schema
version. Re-importing the same structure (by InChIKey) returns the existing
molecule row while still recording the fresh import attempt in the audit trail.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import config
from . import provenance

SCHEMA_VERSION = 4

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS molecules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    name TEXT,
    input_kind TEXT NOT NULL,
    input_value TEXT NOT NULL,
    input_hash TEXT NOT NULL,
    canonical_smiles TEXT NOT NULL,
    inchikey TEXT,
    formula TEXT NOT NULL,
    descriptors_json TEXT NOT NULL,
    flags_json TEXT NOT NULL,
    source_label TEXT NOT NULL,
    source_ref TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS ix_molecules_inchikey
    ON molecules(inchikey) WHERE inchikey IS NOT NULL;

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    kind TEXT NOT NULL,
    code_version TEXT NOT NULL,
    rdkit_version TEXT NOT NULL,
    params_json TEXT NOT NULL,
    params_hash TEXT NOT NULL,
    seed INTEGER,
    status TEXT NOT NULL,
    molecule_id INTEGER,
    FOREIGN KEY(molecule_id) REFERENCES molecules(id)
);

CREATE TABLE IF NOT EXISTS predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    run_id INTEGER NOT NULL,
    molecule_id INTEGER NOT NULL,
    endpoint TEXT NOT NULL,
    value REAL,
    unit TEXT NOT NULL,
    model_name TEXT NOT NULL,
    model_version TEXT NOT NULL,
    method TEXT,
    uncertainty REAL,
    uncertainty_kind TEXT NOT NULL,
    evidence_refs_json TEXT,
    FOREIGN KEY(run_id) REFERENCES runs(id),
    FOREIGN KEY(molecule_id) REFERENCES molecules(id)
);

CREATE TABLE IF NOT EXISTS provenance_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id INTEGER,
    action TEXT NOT NULL,
    input_hash TEXT,
    detail_json TEXT
);

-- M3 target library (schema v2, additive; DR-0008). All external data carries
-- its source + id + retrieval time; files also carry a sha256. review_state
-- starts 'unreviewed' (AI only proposes; §5 governance).
CREATE TABLE IF NOT EXISTS targets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    chembl_target_id TEXT,
    uniprot_accession TEXT,
    pref_name TEXT NOT NULL,
    organism TEXT,
    target_type TEXT,
    review_state TEXT NOT NULL DEFAULT 'unreviewed',
    cache_dir TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS ix_targets_chembl
    ON targets(chembl_target_id) WHERE chembl_target_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS target_structures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    target_id INTEGER NOT NULL,
    source TEXT NOT NULL,            -- 'PDB' | 'AlphaFold'
    source_id TEXT NOT NULL,         -- e.g. '7BW1'
    file_format TEXT NOT NULL,       -- 'mmcif' | 'pdb'
    cache_path TEXT NOT NULL,        -- relative to data dir
    sha256 TEXT NOT NULL,
    title TEXT,
    method TEXT,
    resolution REAL,
    retrieved_at TEXT NOT NULL,
    FOREIGN KEY(target_id) REFERENCES targets(id)
);
CREATE UNIQUE INDEX IF NOT EXISTS ix_structures_target_src
    ON target_structures(target_id, source, source_id);

CREATE TABLE IF NOT EXISTS target_ligands (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    target_id INTEGER NOT NULL,
    chembl_molecule_id TEXT,
    smiles TEXT,
    pref_name TEXT,
    activity_type TEXT,              -- e.g. 'IC50'
    activity_value REAL,
    activity_unit TEXT,
    assay_chembl_id TEXT,
    is_cocrystal INTEGER NOT NULL DEFAULT 0,
    pdb_ligand_code TEXT,
    retrieved_at TEXT NOT NULL,
    FOREIGN KEY(target_id) REFERENCES targets(id)
);

CREATE TABLE IF NOT EXISTS pockets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    target_id INTEGER NOT NULL,
    structure_id INTEGER NOT NULL,
    kind TEXT NOT NULL,              -- 'ligand_box' | 'residue_set' | 'manual_box'
    definition_json TEXT NOT NULL,   -- box center+size and/or residue list
    derived_from TEXT,               -- e.g. 'cocrystal:NDX' | 'manual'
    FOREIGN KEY(target_id) REFERENCES targets(id),
    FOREIGN KEY(structure_id) REFERENCES target_structures(id)
);

-- M4 (docking), schema v3. One row per dock invocation; failures are
-- first-class (status != 'ok', zero poses). Full parameters + seed + engine
-- version are stored so a run reproduces bit-for-bit on the same machine.
CREATE TABLE IF NOT EXISTS docking_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    target_id INTEGER NOT NULL,
    structure_id INTEGER NOT NULL,
    pocket_id INTEGER NOT NULL,
    ligand_source TEXT NOT NULL,     -- 'library:<mol_id>' | 'cocrystal:<code>' | 'smiles'
    ligand_ref TEXT NOT NULL,        -- the molecule id / code / SMILES docked
    engine_name TEXT NOT NULL,       -- 'vina'
    engine_version TEXT NOT NULL,    -- '1.2.5'
    engine_tier TEXT NOT NULL,       -- 'L' | 'P'
    box_cx REAL, box_cy REAL, box_cz REAL,
    box_sx REAL, box_sy REAL, box_sz REAL,
    exhaustiveness INTEGER,
    num_modes INTEGER,
    energy_range REAL,
    seed INTEGER,
    params_json TEXT NOT NULL,       -- full parameter dump (nothing implicit)
    status TEXT NOT NULL,            -- 'ok'|'prep_failed'|'no_pose'|'timeout'|'error'
    status_detail TEXT,              -- honest failure reason when not 'ok'
    review_state TEXT NOT NULL DEFAULT 'unreviewed',
    FOREIGN KEY(target_id) REFERENCES targets(id),
    FOREIGN KEY(structure_id) REFERENCES target_structures(id),
    FOREIGN KEY(pocket_id) REFERENCES pockets(id)
);

CREATE TABLE IF NOT EXISTS docking_poses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    run_id INTEGER NOT NULL,
    mode_rank INTEGER NOT NULL,      -- 1 = best
    affinity_kcal_mol REAL NOT NULL, -- Vina score (always labelled with its unit)
    rmsd_lb REAL,                    -- Vina's own bounds vs. its top mode
    rmsd_ub REAL,
    pose_sdf_path TEXT,              -- relative to data dir
    sha256 TEXT,
    FOREIGN KEY(run_id) REFERENCES docking_runs(id)
);
CREATE INDEX IF NOT EXISTS ix_poses_run ON docking_poses(run_id);

-- M6 (generation), schema v4. Generated candidates are permanently labelled
-- model output (DR-0013): the candidate row carries generator + seed +
-- parameters + parent, so the label survives molecule dedupe.
CREATE TABLE IF NOT EXISTS generation_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    generator_name TEXT NOT NULL,    -- 'analog-enumerator' | 'reinvent4'
    generator_version TEXT NOT NULL,
    generator_tier TEXT NOT NULL,    -- 'L' | 'P'
    method_label TEXT NOT NULL,
    seed_smiles TEXT NOT NULL,
    seed_molecule_id INTEGER,
    seed INTEGER NOT NULL,
    params_json TEXT NOT NULL,
    status TEXT NOT NULL,            -- 'ok'|'partial_budget'|'empty'|'error'
    status_detail TEXT,
    requested_count INTEGER NOT NULL,
    produced_count INTEGER NOT NULL DEFAULT 0,
    pool_size INTEGER,
    rejected_json TEXT NOT NULL DEFAULT '{}',
    elapsed_s REAL,
    review_state TEXT NOT NULL DEFAULT 'unreviewed',
    FOREIGN KEY(seed_molecule_id) REFERENCES molecules(id)
);

CREATE TABLE IF NOT EXISTS generation_candidates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    run_id INTEGER NOT NULL,
    molecule_id INTEGER NOT NULL,
    rank_in_run INTEGER NOT NULL,
    transformation TEXT NOT NULL,
    parent_smiles TEXT NOT NULL,
    similarity_to_seed REAL,
    is_novel_vs_library INTEGER NOT NULL DEFAULT 1,
    model_output INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY(run_id) REFERENCES generation_runs(id),
    FOREIGN KEY(molecule_id) REFERENCES molecules(id)
);
CREATE INDEX IF NOT EXISTS ix_gen_candidates_run ON generation_candidates(run_id);
CREATE INDEX IF NOT EXISTS ix_gen_candidates_molecule ON generation_candidates(molecule_id);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect(db_file: Path | str | None = None) -> sqlite3.Connection:
    path = Path(db_file) if db_file is not None else config.db_path()
    if path != Path(":memory:") and str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: FastAPI serves sync endpoints from a threadpool,
    # so the single local connection is touched from worker threads. Safe here
    # because this is a local, single-user app with low concurrency and SQLite
    # serializes writes itself; revisit with a connection pool if that changes.
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(_SCHEMA)
    conn.execute(
        "INSERT INTO meta(key, value) VALUES('schema_version', ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (str(SCHEMA_VERSION),),
    )
    conn.commit()


# --------------------------------------------------------------------------- #
# Writes
# --------------------------------------------------------------------------- #

def record_provenance(
    conn: sqlite3.Connection,
    entity_type: str,
    entity_id: int | None,
    action: str,
    input_hash: str | None = None,
    detail: dict[str, Any] | None = None,
) -> int:
    cur = conn.execute(
        "INSERT INTO provenance_records(created_at, entity_type, entity_id, action, input_hash, detail_json) "
        "VALUES(?,?,?,?,?,?)",
        (_now(), entity_type, entity_id, action, input_hash, json.dumps(detail or {})),
    )
    conn.commit()
    return int(cur.lastrowid)


def add_run(
    conn: sqlite3.Connection,
    kind: str,
    params: dict[str, Any],
    *,
    molecule_id: int | None = None,
    seed: int | None = None,
    status: str = "completed",
    rdkit_version: str = "",
) -> int:
    cur = conn.execute(
        "INSERT INTO runs(created_at, kind, code_version, rdkit_version, params_json, params_hash, seed, status, molecule_id) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        (
            _now(),
            kind,
            config.code_version(),
            rdkit_version,
            json.dumps(params, default=str),
            provenance.params_hash(params),
            seed,
            status,
            molecule_id,
        ),
    )
    conn.commit()
    return int(cur.lastrowid)


def add_prediction(conn: sqlite3.Connection, run_id: int, molecule_id: int, item: dict[str, Any]) -> int:
    cur = conn.execute(
        "INSERT INTO predictions(created_at, run_id, molecule_id, endpoint, value, unit, model_name, "
        "model_version, method, uncertainty, uncertainty_kind, evidence_refs_json) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            _now(),
            run_id,
            molecule_id,
            item["endpoint"],
            float(item["value"]) if isinstance(item["value"], (int, float)) else None,
            item["unit"],
            item["model_name"],
            item["model_version"],
            item.get("method"),
            item.get("uncertainty"),
            item.get("uncertainty_kind", "unknown"),
            json.dumps(item.get("evidence_refs", [])),
        ),
    )
    conn.commit()
    return int(cur.lastrowid)


def upsert_molecule(
    conn: sqlite3.Connection,
    *,
    name: str | None,
    input_kind: str,
    input_value: str,
    canonical_smiles: str,
    inchikey: str | None,
    formula: str,
    descriptors: list[dict[str, Any]],
    flags: dict[str, Any],
    source_label: str,
    source_ref: str | None,
) -> tuple[int, bool]:
    """Insert a molecule, or return the existing row id if the InChIKey matches.

    Returns ``(molecule_id, created)`` where ``created`` is False on dedupe.
    The import attempt is always recorded in provenance regardless of dedupe.
    """
    in_hash = provenance.input_hash(input_kind, input_value)

    if inchikey:
        existing = conn.execute(
            "SELECT id FROM molecules WHERE inchikey = ?", (inchikey,)
        ).fetchone()
        if existing:
            mid = int(existing["id"])
            record_provenance(
                conn, "molecule", mid, "import-dedupe", in_hash,
                {"input_kind": input_kind, "input_value": input_value, "inchikey": inchikey},
            )
            return mid, False

    cur = conn.execute(
        "INSERT INTO molecules(created_at, name, input_kind, input_value, input_hash, canonical_smiles, "
        "inchikey, formula, descriptors_json, flags_json, source_label, source_ref) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            _now(), name, input_kind, input_value, in_hash, canonical_smiles, inchikey, formula,
            json.dumps(descriptors), json.dumps(flags), source_label, source_ref,
        ),
    )
    conn.commit()
    mid = int(cur.lastrowid)
    record_provenance(
        conn, "molecule", mid, "import-create", in_hash,
        {"input_kind": input_kind, "input_value": input_value, "inchikey": inchikey, "source_ref": source_ref},
    )
    return mid, True


# --------------------------------------------------------------------------- #
# Reads
# --------------------------------------------------------------------------- #

def get_molecule(conn: sqlite3.Connection, molecule_id: int) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM molecules WHERE id = ?", (molecule_id,)).fetchone()
    if row is None:
        return None
    d = _molecule_row_to_dict(row)
    origin = generation_origin_for_molecule(conn, molecule_id)
    d["is_model_output"] = origin is not None
    d["generation"] = origin
    return d


def list_molecules(conn: sqlite3.Connection, limit: int = 200) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM molecules ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    out = []
    for r in rows:
        d = _molecule_row_to_dict(r)
        origin = generation_origin_for_molecule(conn, d["id"])
        d["is_model_output"] = origin is not None
        d["generation"] = origin
        out.append(d)
    return out


def predictions_for_molecule(
    conn: sqlite3.Connection, molecule_id: int, run_kind: str | None = None
) -> list[dict[str, Any]]:
    """Stored predictions for a molecule, optionally filtered by run kind."""
    q = (
        "SELECT p.* FROM predictions p JOIN runs r ON p.run_id = r.id "
        "WHERE p.molecule_id = ?"
    )
    params: list[Any] = [molecule_id]
    if run_kind:
        q += " AND r.kind = ?"
        params.append(run_kind)
    q += " ORDER BY p.id"
    rows = conn.execute(q, params).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["evidence_refs"] = json.loads(d.pop("evidence_refs_json") or "[]")
        out.append(d)
    return out


def provenance_for(conn: sqlite3.Connection, entity_type: str, entity_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM provenance_records WHERE entity_type = ? AND entity_id = ? ORDER BY id",
        (entity_type, entity_id),
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["detail"] = json.loads(d.pop("detail_json") or "{}")
        out.append(d)
    return out


def _molecule_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["descriptors"] = json.loads(d.pop("descriptors_json"))
    d["flags"] = json.loads(d.pop("flags_json"))
    return d


# --------------------------------------------------------------------------- #
# M3 target library (DR-0008)
# --------------------------------------------------------------------------- #

def upsert_target(
    conn: sqlite3.Connection,
    *,
    chembl_target_id: str | None,
    uniprot_accession: str | None,
    pref_name: str,
    organism: str | None,
    target_type: str | None,
    cache_dir: str,
) -> tuple[int, bool]:
    """Insert a target, or return the existing row if the ChEMBL id matches.

    Returns ``(target_id, created)``; the import attempt is always recorded.
    """
    if chembl_target_id:
        existing = conn.execute(
            "SELECT id FROM targets WHERE chembl_target_id = ?", (chembl_target_id,)
        ).fetchone()
        if existing:
            tid = int(existing["id"])
            record_provenance(
                conn, "target", tid, "import-dedupe", None,
                {"chembl_target_id": chembl_target_id, "uniprot": uniprot_accession},
            )
            return tid, False

    cur = conn.execute(
        "INSERT INTO targets(created_at, chembl_target_id, uniprot_accession, pref_name, "
        "organism, target_type, review_state, cache_dir) VALUES(?,?,?,?,?,?, 'unreviewed', ?)",
        (_now(), chembl_target_id, uniprot_accession, pref_name, organism, target_type, cache_dir),
    )
    conn.commit()
    tid = int(cur.lastrowid)
    record_provenance(
        conn, "target", tid, "import-create", None,
        {"chembl_target_id": chembl_target_id, "uniprot": uniprot_accession,
         "pref_name": pref_name, "organism": organism},
    )
    return tid, True


def add_structure(
    conn: sqlite3.Connection,
    target_id: int,
    *,
    source: str,
    source_id: str,
    file_format: str,
    cache_path: str,
    sha256: str,
    title: str | None,
    method: str | None,
    resolution: float | None,
    retrieved_at: str,
) -> int:
    cur = conn.execute(
        "INSERT INTO target_structures(created_at, target_id, source, source_id, file_format, "
        "cache_path, sha256, title, method, resolution, retrieved_at) VALUES(?,?,?,?,?,?,?,?,?,?,?) "
        "ON CONFLICT(target_id, source, source_id) DO UPDATE SET "
        "cache_path=excluded.cache_path, sha256=excluded.sha256, title=excluded.title, "
        "method=excluded.method, resolution=excluded.resolution, retrieved_at=excluded.retrieved_at",
        (_now(), target_id, source, source_id, file_format, cache_path, sha256,
         title, method, resolution, retrieved_at),
    )
    conn.commit()
    row = conn.execute(
        "SELECT id FROM target_structures WHERE target_id=? AND source=? AND source_id=?",
        (target_id, source, source_id),
    ).fetchone()
    sid = int(row["id"])
    record_provenance(
        conn, "target_structure", sid, "fetch", sha256,
        {"source": source, "source_id": source_id, "cache_path": cache_path},
    )
    return sid


def add_ligand(conn: sqlite3.Connection, target_id: int, lig: dict[str, Any]) -> int:
    cur = conn.execute(
        "INSERT INTO target_ligands(created_at, target_id, chembl_molecule_id, smiles, pref_name, "
        "activity_type, activity_value, activity_unit, assay_chembl_id, is_cocrystal, pdb_ligand_code, "
        "retrieved_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            _now(), target_id, lig.get("chembl_molecule_id"), lig.get("smiles"), lig.get("pref_name"),
            lig.get("activity_type"), lig.get("activity_value"), lig.get("activity_unit"),
            lig.get("assay_chembl_id"), 1 if lig.get("is_cocrystal") else 0,
            lig.get("pdb_ligand_code"), lig.get("retrieved_at", _now()),
        ),
    )
    conn.commit()
    return int(cur.lastrowid)


def add_pocket(
    conn: sqlite3.Connection,
    target_id: int,
    structure_id: int,
    *,
    kind: str,
    definition: dict[str, Any],
    derived_from: str | None,
) -> int:
    cur = conn.execute(
        "INSERT INTO pockets(created_at, target_id, structure_id, kind, definition_json, derived_from) "
        "VALUES(?,?,?,?,?,?)",
        (_now(), target_id, structure_id, kind, json.dumps(definition), derived_from),
    )
    conn.commit()
    pid = int(cur.lastrowid)
    record_provenance(
        conn, "pocket", pid, "create", None,
        {"kind": kind, "derived_from": derived_from, "structure_id": structure_id},
    )
    return pid


def get_target(conn: sqlite3.Connection, target_id: int) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM targets WHERE id = ?", (target_id,)).fetchone()
    return dict(row) if row else None


def get_target_by_chembl(conn: sqlite3.Connection, chembl_target_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM targets WHERE chembl_target_id = ?", (chembl_target_id,)
    ).fetchone()
    return dict(row) if row else None


def list_targets(conn: sqlite3.Connection, limit: int = 200) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM targets ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def get_structure(conn: sqlite3.Connection, structure_id: int) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM target_structures WHERE id = ?", (structure_id,)).fetchone()
    return dict(row) if row else None


def structures_for_target(conn: sqlite3.Connection, target_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM target_structures WHERE target_id = ? ORDER BY id", (target_id,)
    ).fetchall()
    return [dict(r) for r in rows]


def ligands_for_target(conn: sqlite3.Connection, target_id: int, limit: int = 500) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM target_ligands WHERE target_id = ? ORDER BY is_cocrystal DESC, id LIMIT ?",
        (target_id, limit),
    ).fetchall()
    return [dict(r) for r in rows]


def pockets_for_target(conn: sqlite3.Connection, target_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM pockets WHERE target_id = ? ORDER BY id", (target_id,)
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["definition"] = json.loads(d.pop("definition_json"))
        out.append(d)
    return out


def get_pocket(conn: sqlite3.Connection, pocket_id: int) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM pockets WHERE id = ?", (pocket_id,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["definition"] = json.loads(d.pop("definition_json"))
    return d


# --------------------------------------------------------------------------- #
# Docking (M4, schema v3)
# --------------------------------------------------------------------------- #

def create_docking_run(
    conn: sqlite3.Connection,
    *,
    target_id: int,
    structure_id: int,
    pocket_id: int,
    ligand_source: str,
    ligand_ref: str,
    engine_name: str,
    engine_version: str,
    engine_tier: str,
    box_center: tuple[float, float, float],
    box_size: tuple[float, float, float],
    exhaustiveness: int | None,
    num_modes: int | None,
    energy_range: float | None,
    seed: int | None,
    params: dict[str, Any],
    status: str = "ok",
    status_detail: str | None = None,
) -> int:
    """Create one docking-run row. A failed run is created with status != 'ok'
    and no poses — failures are recorded, never dropped (§8)."""
    cur = conn.execute(
        "INSERT INTO docking_runs("
        "created_at, target_id, structure_id, pocket_id, ligand_source, ligand_ref, "
        "engine_name, engine_version, engine_tier, "
        "box_cx, box_cy, box_cz, box_sx, box_sy, box_sz, "
        "exhaustiveness, num_modes, energy_range, seed, params_json, status, status_detail) "
        "VALUES(?,?,?,?,?,?, ?,?,?, ?,?,?,?,?,?, ?,?,?,?,?,?,?)",
        (
            _now(), target_id, structure_id, pocket_id, ligand_source, ligand_ref,
            engine_name, engine_version, engine_tier,
            box_center[0], box_center[1], box_center[2],
            box_size[0], box_size[1], box_size[2],
            exhaustiveness, num_modes, energy_range, seed,
            json.dumps(params), status, status_detail,
        ),
    )
    conn.commit()
    run_id = int(cur.lastrowid)
    record_provenance(
        conn, "docking_run", run_id, "dock", None,
        {
            "engine": f"{engine_name} {engine_version}", "tier": engine_tier,
            "ligand_source": ligand_source, "ligand_ref": ligand_ref,
            "structure_id": structure_id, "pocket_id": pocket_id,
            "seed": seed, "status": status,
        },
    )
    return run_id


def set_docking_status(
    conn: sqlite3.Connection, run_id: int, status: str, detail: str | None = None
) -> None:
    conn.execute(
        "UPDATE docking_runs SET status = ?, status_detail = ? WHERE id = ?",
        (status, detail, run_id),
    )
    conn.commit()


def add_docking_pose(
    conn: sqlite3.Connection,
    run_id: int,
    *,
    mode_rank: int,
    affinity_kcal_mol: float,
    rmsd_lb: float | None = None,
    rmsd_ub: float | None = None,
    pose_sdf_path: str | None = None,
    sha256: str | None = None,
) -> int:
    cur = conn.execute(
        "INSERT INTO docking_poses("
        "created_at, run_id, mode_rank, affinity_kcal_mol, rmsd_lb, rmsd_ub, pose_sdf_path, sha256) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (_now(), run_id, mode_rank, affinity_kcal_mol, rmsd_lb, rmsd_ub, pose_sdf_path, sha256),
    )
    conn.commit()
    return int(cur.lastrowid)


def _docking_run_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["params"] = json.loads(d.pop("params_json"))
    d["box_center"] = [d.pop("box_cx"), d.pop("box_cy"), d.pop("box_cz")]
    d["box_size"] = [d.pop("box_sx"), d.pop("box_sy"), d.pop("box_sz")]
    return d


def get_docking_run(conn: sqlite3.Connection, run_id: int) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM docking_runs WHERE id = ?", (run_id,)).fetchone()
    return _docking_run_row_to_dict(row) if row else None


def docking_runs_for_target(
    conn: sqlite3.Connection, target_id: int, limit: int = 200
) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM docking_runs WHERE target_id = ? ORDER BY id DESC LIMIT ?",
        (target_id, limit),
    ).fetchall()
    return [_docking_run_row_to_dict(r) for r in rows]


def poses_for_run(conn: sqlite3.Connection, run_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM docking_poses WHERE run_id = ? ORDER BY mode_rank", (run_id,)
    ).fetchall()
    return [dict(r) for r in rows]


# --------------------------------------------------------------------------- #
# Generation (M6, schema v4, DR-0013)
# --------------------------------------------------------------------------- #

def create_generation_run(
    conn: sqlite3.Connection,
    *,
    generator_name: str,
    generator_version: str,
    generator_tier: str,
    method_label: str,
    seed_smiles: str,
    seed_molecule_id: int | None,
    seed: int,
    params: dict[str, Any],
    status: str,
    status_detail: str | None,
    requested_count: int,
    pool_size: int | None,
    rejected: dict[str, int],
    elapsed_s: float | None,
) -> int:
    cur = conn.execute(
        "INSERT INTO generation_runs(created_at, generator_name, generator_version, "
        "generator_tier, method_label, seed_smiles, seed_molecule_id, seed, params_json, "
        "status, status_detail, requested_count, pool_size, rejected_json, elapsed_s) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (_now(), generator_name, generator_version, generator_tier, method_label,
         seed_smiles, seed_molecule_id, seed, json.dumps(params), status,
         status_detail, requested_count, pool_size, json.dumps(rejected), elapsed_s),
    )
    conn.commit()
    run_id = int(cur.lastrowid)
    record_provenance(
        conn, "generation_run", run_id, "generate", None,
        {"generator": f"{generator_name} {generator_version}", "tier": generator_tier,
         "seed": seed, "status": status, "seed_smiles": seed_smiles},
    )
    return run_id


def add_generation_candidate(
    conn: sqlite3.Connection,
    run_id: int,
    *,
    molecule_id: int,
    rank_in_run: int,
    transformation: str,
    parent_smiles: str,
    similarity_to_seed: float | None,
    is_novel_vs_library: bool,
) -> int:
    cur = conn.execute(
        "INSERT INTO generation_candidates(created_at, run_id, molecule_id, rank_in_run, "
        "transformation, parent_smiles, similarity_to_seed, is_novel_vs_library, model_output) "
        "VALUES(?,?,?,?,?,?,?,?,1)",
        (_now(), run_id, molecule_id, rank_in_run, transformation, parent_smiles,
         similarity_to_seed, 1 if is_novel_vs_library else 0),
    )
    conn.commit()
    conn.execute(
        "UPDATE generation_runs SET produced_count = produced_count + 1 WHERE id = ?",
        (run_id,),
    )
    conn.commit()
    return int(cur.lastrowid)


def _generation_run_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["params"] = json.loads(d.pop("params_json"))
    d["rejected"] = json.loads(d.pop("rejected_json") or "{}")
    d["is_model_output"] = True
    return d


def get_generation_run(conn: sqlite3.Connection, run_id: int) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM generation_runs WHERE id = ?", (run_id,)).fetchone()
    return _generation_run_row_to_dict(row) if row else None


def list_generation_runs(conn: sqlite3.Connection, limit: int = 50) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM generation_runs ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    return [_generation_run_row_to_dict(r) for r in rows]


def generation_candidates_for_run(conn: sqlite3.Connection, run_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT gc.*, m.canonical_smiles, m.formula, m.name AS molecule_name, "
        "m.source_label AS molecule_source_label "
        "FROM generation_candidates gc JOIN molecules m ON gc.molecule_id = m.id "
        "WHERE gc.run_id = ? ORDER BY gc.rank_in_run",
        (run_id,),
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["is_model_output"] = bool(d.pop("model_output"))
        d["is_novel_vs_library"] = bool(d["is_novel_vs_library"])
        out.append(d)
    return out


def generation_origin_for_molecule(
    conn: sqlite3.Connection, molecule_id: int
) -> dict[str, Any] | None:
    """Model-output provenance for a molecule, if it was ever generated.

    The candidate row is the label of record (DR-0013): it survives
    molecule dedupe, so a generated structure that already existed in
    the library still reports its generation origin.
    """
    row = conn.execute(
        "SELECT gc.id AS candidate_id, gc.run_id, gc.transformation, "
        "gc.parent_smiles, gc.similarity_to_seed, gc.is_novel_vs_library, "
        "gr.generator_name, gr.generator_version, gr.generator_tier, "
        "gr.method_label, gr.seed, gr.created_at AS run_created_at "
        "FROM generation_candidates gc "
        "JOIN generation_runs gr ON gc.run_id = gr.id "
        "WHERE gc.molecule_id = ? ORDER BY gc.id DESC LIMIT 1",
        (molecule_id,),
    ).fetchone()
    if row is None:
        return None
    d = dict(row)
    d["is_model_output"] = True
    d["is_novel_vs_library"] = bool(d["is_novel_vs_library"])
    return d


def poses_for_runs(
    conn: sqlite3.Connection, run_ids: list[int]
) -> dict[int, list[dict[str, Any]]]:
    """Poses for many docking runs in ONE query (M6 hardening: kills the
    per-run N+1 in ranking / docking list)."""
    if not run_ids:
        return {}
    placeholders = ",".join("?" for _ in run_ids)
    rows = conn.execute(
        f"SELECT * FROM docking_poses WHERE run_id IN ({placeholders}) "
        "ORDER BY run_id, mode_rank",
        run_ids,
    ).fetchall()
    out: dict[int, list[dict[str, Any]]] = {rid: [] for rid in run_ids}
    for r in rows:
        d = dict(r)
        out[d["run_id"]].append(d)
    return out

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

SCHEMA_VERSION = 1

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
    return _molecule_row_to_dict(row) if row else None


def list_molecules(conn: sqlite3.Connection, limit: int = 200) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM molecules ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    return [_molecule_row_to_dict(r) for r in rows]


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

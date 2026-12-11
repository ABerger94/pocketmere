"""M4-1: docking store (schema v3) — runs, poses, failures, in-place upgrade."""

from __future__ import annotations

import sqlite3

from pocketmere import store


def _seed_target_structure_pocket(conn):
    tid, _ = store.upsert_target(
        conn, chembl_target_id="CHEMBL1856", uniprot_accession="P31213",
        pref_name="5AR2", organism="Homo sapiens", target_type="SINGLE PROTEIN",
        cache_dir="targets/CHEMBL1856",
    )
    sid = store.add_structure(
        conn, tid, source="PDB", source_id="7BW1", file_format="mmcif",
        cache_path="targets/CHEMBL1856/structures/7BW1.cif", sha256="deadbeef",
        title="5AR2", method="X-RAY DIFFRACTION", resolution=2.8,
        retrieved_at="2026-12-10T00:00:00Z",
    )
    pid = store.add_pocket(
        conn, tid, sid, kind="ligand_box",
        definition={"center": [-29.5, 15.1, 37.1], "size": [29.5, 20.6, 24.4]},
        derived_from="cocrystal:NDX",
    )
    return tid, sid, pid


def test_schema_v3_tables_present(tmp_db):
    names = {
        r["name"]
        for r in tmp_db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    }
    assert {"docking_runs", "docking_poses"} <= names
    assert tmp_db.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()["value"] == "4"  # M6 bumped v3 -> v4
    assert store.SCHEMA_VERSION == 4


def test_create_run_with_poses_roundtrip(tmp_db):
    tid, sid, pid = _seed_target_structure_pocket(tmp_db)
    run_id = store.create_docking_run(
        tmp_db, target_id=tid, structure_id=sid, pocket_id=pid,
        ligand_source="smiles", ligand_ref="CC(=O)Oc1ccccc1C(=O)O",
        engine_name="vina", engine_version="1.2.5", engine_tier="L",
        box_center=(-29.5, 15.1, 37.1), box_size=(22.0, 22.0, 22.0),
        exhaustiveness=8, num_modes=9, energy_range=3.0, seed=42,
        params={"exhaustiveness": 8, "num_modes": 9, "energy_range": 3.0, "seed": 42},
        status="ok",
    )
    # poses added out of order; read back sorted by mode_rank
    store.add_docking_pose(tmp_db, run_id, mode_rank=2, affinity_kcal_mol=-7.1,
                           rmsd_lb=1.2, rmsd_ub=2.3, pose_sdf_path="d/2.sdf", sha256="b")
    store.add_docking_pose(tmp_db, run_id, mode_rank=1, affinity_kcal_mol=-8.4,
                           rmsd_lb=0.0, rmsd_ub=0.0, pose_sdf_path="d/1.sdf", sha256="a")

    run = store.get_docking_run(tmp_db, run_id)
    assert run["status"] == "ok"
    assert run["engine_version"] == "1.2.5"
    assert run["seed"] == 42
    assert run["box_center"] == [-29.5, 15.1, 37.1]
    assert run["params"]["num_modes"] == 9
    assert run["review_state"] == "unreviewed"  # AI never sets higher (§5)

    poses = store.poses_for_run(tmp_db, run_id)
    assert [p["mode_rank"] for p in poses] == [1, 2]
    assert poses[0]["affinity_kcal_mol"] == -8.4  # best first
    assert store.provenance_for(tmp_db, "docking_run", run_id)


def test_failed_run_is_recorded_with_zero_poses(tmp_db):
    """A failure is a first-class row (status != ok), never dropped (§8)."""
    tid, sid, pid = _seed_target_structure_pocket(tmp_db)
    run_id = store.create_docking_run(
        tmp_db, target_id=tid, structure_id=sid, pocket_id=pid,
        ligand_source="smiles", ligand_ref="not-a-smiles",
        engine_name="vina", engine_version="1.2.5", engine_tier="L",
        box_center=(0.0, 0.0, 0.0), box_size=(22.0, 22.0, 22.0),
        exhaustiveness=8, num_modes=9, energy_range=3.0, seed=1,
        params={"exhaustiveness": 8}, status="prep_failed",
        status_detail="RDKit could not parse the ligand SMILES",
    )
    run = store.get_docking_run(tmp_db, run_id)
    assert run["status"] == "prep_failed"
    assert "could not parse" in run["status_detail"]
    assert store.poses_for_run(tmp_db, run_id) == []

    # status can also be updated after the fact
    store.set_docking_status(tmp_db, run_id, "error", "engine exited 1")
    assert store.get_docking_run(tmp_db, run_id)["status"] == "error"


def test_init_db_upgrades_v2_database_in_place(tmp_path):
    """A pre-existing v2 database gains the v3 docking tables additively on open."""
    db = tmp_path / "v2.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    c.execute("INSERT INTO meta VALUES('schema_version','2')")
    # a minimal targets table with one row, as a v2 DB would have
    c.execute("CREATE TABLE targets(id INTEGER PRIMARY KEY AUTOINCREMENT, chembl_target_id TEXT)")
    c.execute("INSERT INTO targets(chembl_target_id) VALUES('CHEMBL1856')")
    c.commit()
    c.close()

    conn = store.connect(db)
    store.init_db(conn)
    names = {
        r["name"]
        for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    }
    assert {"docking_runs", "docking_poses"} <= names
    assert conn.execute("SELECT COUNT(*) c FROM targets").fetchone()["c"] == 1  # old row survives
    assert conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()["value"] == "4"
    conn.close()

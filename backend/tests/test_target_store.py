"""M3-1: target-library store (targets/structures/ligands/pockets + provenance)."""

from __future__ import annotations

from pocketmere import store


def test_schema_version_current(tmp_db):
    # M3 introduced v2; M4 bumped to v3; M6 bumped to v4. Assert against the module constant so
    # this stays correct as the schema grows.
    row = tmp_db.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
    assert row["value"] == str(store.SCHEMA_VERSION) == "4"


def test_upsert_target_dedupes_on_chembl_id(tmp_db):
    tid, created = store.upsert_target(
        tmp_db, chembl_target_id="CHEMBL1856", uniprot_accession="P31213",
        pref_name="3-oxo-5-alpha-steroid 4-dehydrogenase 2", organism="Homo sapiens",
        target_type="SINGLE PROTEIN", cache_dir="targets/CHEMBL1856",
    )
    assert created is True
    tid2, created2 = store.upsert_target(
        tmp_db, chembl_target_id="CHEMBL1856", uniprot_accession="P31213",
        pref_name="dup", organism="Homo sapiens", target_type="SINGLE PROTEIN",
        cache_dir="targets/CHEMBL1856",
    )
    assert tid2 == tid and created2 is False
    # both the create and the dedupe are in the audit trail
    prov = store.provenance_for(tmp_db, "target", tid)
    actions = {p["action"] for p in prov}
    assert "import-create" in actions and "import-dedupe" in actions
    # default governance state is unreviewed (AI only proposes)
    assert store.get_target(tmp_db, tid)["review_state"] == "unreviewed"


def test_structure_add_is_idempotent_and_provenanced(tmp_db):
    tid, _ = store.upsert_target(
        tmp_db, chembl_target_id="CHEMBL1856", uniprot_accession="P31213",
        pref_name="5AR2", organism="Homo sapiens", target_type="SINGLE PROTEIN",
        cache_dir="targets/CHEMBL1856",
    )
    sid = store.add_structure(
        tmp_db, tid, source="PDB", source_id="7BW1", file_format="mmcif",
        cache_path="targets/CHEMBL1856/structures/7BW1.cif", sha256="abc123",
        title="5AR2 + finasteride", method="X-RAY DIFFRACTION", resolution=2.8,
        retrieved_at="2026-12-10T00:00:00Z",
    )
    # re-adding the same (target, source, source_id) updates in place, no dupe
    sid2 = store.add_structure(
        tmp_db, tid, source="PDB", source_id="7BW1", file_format="mmcif",
        cache_path="targets/CHEMBL1856/structures/7BW1.cif", sha256="def456",
        title="5AR2 + finasteride", method="X-RAY DIFFRACTION", resolution=2.8,
        retrieved_at="2026-12-10T01:00:00Z",
    )
    assert sid2 == sid
    structs = store.structures_for_target(tmp_db, tid)
    assert len(structs) == 1 and structs[0]["sha256"] == "def456"
    assert store.provenance_for(tmp_db, "target_structure", sid)


def test_ligands_cocrystal_sorts_first(tmp_db):
    tid, _ = store.upsert_target(
        tmp_db, chembl_target_id="CHEMBL1856", uniprot_accession="P31213",
        pref_name="5AR2", organism="Homo sapiens", target_type="SINGLE PROTEIN",
        cache_dir="targets/CHEMBL1856",
    )
    store.add_ligand(tmp_db, tid, {"chembl_molecule_id": "CHEMBL710", "smiles": "C",
                                   "pref_name": "finasteride", "activity_type": "IC50",
                                   "activity_value": 1.0, "activity_unit": "nM"})
    store.add_ligand(tmp_db, tid, {"pref_name": "NDX adduct", "is_cocrystal": True,
                                   "pdb_ligand_code": "NDX"})
    ligs = store.ligands_for_target(tmp_db, tid)
    assert len(ligs) == 2
    assert ligs[0]["is_cocrystal"] == 1  # co-crystal first


def test_pocket_roundtrip_with_box(tmp_db):
    tid, _ = store.upsert_target(
        tmp_db, chembl_target_id="CHEMBL1856", uniprot_accession="P31213",
        pref_name="5AR2", organism="Homo sapiens", target_type="SINGLE PROTEIN",
        cache_dir="targets/CHEMBL1856",
    )
    sid = store.add_structure(
        tmp_db, tid, source="PDB", source_id="7BW1", file_format="mmcif",
        cache_path="x.cif", sha256="h", title=None, method=None, resolution=None,
        retrieved_at="2026-12-10T00:00:00Z",
    )
    box = {"center": [-29.55, 15.11, 37.14], "size": [21.5, 12.6, 16.4]}
    pid = store.add_pocket(tmp_db, tid, sid, kind="ligand_box", definition=box,
                           derived_from="cocrystal:NDX")
    pockets = store.pockets_for_target(tmp_db, tid)
    assert len(pockets) == 1
    assert pockets[0]["definition"]["center"] == [-29.55, 15.11, 37.14]
    assert pockets[0]["derived_from"] == "cocrystal:NDX"
    assert store.provenance_for(tmp_db, "pocket", pid)


def test_init_db_upgrades_v1_database_in_place(tmp_path):
    """A pre-existing v1 database gains the v2 tables additively on open."""
    import sqlite3
    db = tmp_path / "old.db"
    # simulate a v1 DB: only the molecules/meta tables, version 1
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    c.execute("INSERT INTO meta VALUES('schema_version','1')")
    c.execute("CREATE TABLE molecules(id INTEGER PRIMARY KEY AUTOINCREMENT, inchikey TEXT)")
    c.execute("INSERT INTO molecules(inchikey) VALUES('AAA-BBB-N')")
    c.commit()
    c.close()

    conn = store.connect(db)
    store.init_db(conn)
    # v2 tables now exist and the old row survives
    assert conn.execute("SELECT COUNT(*) c FROM molecules").fetchone()["c"] == 1
    tid, created = store.upsert_target(
        conn, chembl_target_id="CHEMBL1856", uniprot_accession="P31213",
        pref_name="5AR2", organism="Homo sapiens", target_type="SINGLE PROTEIN",
        cache_dir="targets/CHEMBL1856",
    )
    assert created is True
    # init_db always writes the current schema version (now 3 after M4).
    assert conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()["value"] == str(store.SCHEMA_VERSION)
    conn.close()

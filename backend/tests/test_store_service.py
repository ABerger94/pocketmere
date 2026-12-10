from __future__ import annotations

from pocketmere import service, store


def test_import_creates_molecule_run_and_predictions(tmp_db):
    row = service.import_molecule(tmp_db, "smiles", "CC(=O)Oc1ccccc1C(=O)O", name="aspirin")
    assert row["created"] is True
    assert row["formula"] == "C9H8O4"
    assert len(row["descriptors"]) >= 7

    # A run was recorded with reproducibility fields.
    runs = tmp_db.execute("SELECT * FROM runs WHERE molecule_id = ?", (row["id"],)).fetchall()
    assert len(runs) == 1
    assert runs[0]["rdkit_version"]
    assert runs[0]["code_version"]
    assert runs[0]["params_hash"]

    # Every descriptor was persisted as a labelled prediction row.
    preds = tmp_db.execute("SELECT * FROM predictions WHERE molecule_id = ?", (row["id"],)).fetchall()
    assert len(preds) == len(row["descriptors"])
    for p in preds:
        assert p["model_name"] == "RDKit"
        assert p["model_version"]
        assert p["unit"]
        assert p["uncertainty_kind"]


def test_dedupe_by_inchikey_no_duplicate_predictions(tmp_db):
    # Same structure, two different SMILES spellings -> one stored molecule.
    r1 = service.import_molecule(tmp_db, "smiles", "OC(=O)c1ccccc1OC(C)=O")
    r2 = service.import_molecule(tmp_db, "smiles", "CC(=O)Oc1ccccc1C(=O)O")
    assert r1["id"] == r2["id"]
    assert r2["created"] is False

    preds = tmp_db.execute("SELECT COUNT(*) AS n FROM predictions WHERE molecule_id = ?", (r1["id"],)).fetchone()
    # Predictions written once (on first create), not duplicated on dedupe.
    assert preds["n"] == len(r1["descriptors"])


def test_provenance_trail_records_both_attempts(tmp_db):
    r1 = service.import_molecule(tmp_db, "smiles", "CC(=O)Oc1ccccc1C(=O)O")
    service.import_molecule(tmp_db, "smiles", "OC(=O)c1ccccc1OC(C)=O")  # dedupe
    prov = store.provenance_for(tmp_db, "molecule", r1["id"])
    actions = [p["action"] for p in prov]
    assert "import-create" in actions
    assert "import-dedupe" in actions


def test_schema_version_recorded(tmp_db):
    v = tmp_db.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
    assert v["value"] == str(store.SCHEMA_VERSION)

"""M4-4: docking API endpoints. Hermetic tests need no engine/network; the
live dock is opt-in via POCKETMERE_RUN_LIVE."""

from __future__ import annotations

import os

import pytest

from pocketmere import store


def _seed(db_path: str):
    conn = store.connect(db_path)
    tid, _ = store.upsert_target(
        conn, chembl_target_id="CHEMBL1856", uniprot_accession="P31213",
        pref_name="5AR2", organism="Homo sapiens", target_type="SINGLE PROTEIN",
        cache_dir="targets/CHEMBL1856",
    )
    sid = store.add_structure(
        conn, tid, source="PDB", source_id="7BW1", file_format="mmcif",
        cache_path="targets/CHEMBL1856/structures/7BW1.cif", sha256="x",
        title="t", method="X-RAY", resolution=2.8, retrieved_at="2026-12-10T00:00:00Z",
    )
    pid = store.add_pocket(
        conn, tid, sid, kind="ligand_box",
        definition={"center": [0.0, 0.0, 0.0], "size": [22.0, 22.0, 22.0]},
        derived_from="cocrystal:NDX",
    )
    conn.close()
    return tid, sid, pid


def test_dock_unknown_target_404(client):
    r = client.post("/api/targets/999/dock",
                    json={"pocket_id": 1, "ligand_source": "smiles", "ligand_ref": "CCO"})
    assert r.status_code == 404


def test_dock_unknown_pocket_404(client):
    tid, _, _ = _seed(os.environ["POCKETMERE_DB"])
    r = client.post(f"/api/targets/{tid}/dock",
                    json={"pocket_id": 9999, "ligand_source": "smiles", "ligand_ref": "CCO"})
    # pocket is checked before the engine, so this is a clean 404 (no binary needed)
    assert r.status_code == 404


def test_dock_validation_rejects_bad_source(client):
    tid, _, _ = _seed(os.environ["POCKETMERE_DB"])
    r = client.post(f"/api/targets/{tid}/dock",
                    json={"pocket_id": 1, "ligand_source": "bogus", "ligand_ref": "CCO"})
    assert r.status_code == 422


def test_list_and_get_runs(client):
    tid, sid, pid = _seed(os.environ["POCKETMERE_DB"])
    # no runs yet
    assert client.get(f"/api/targets/{tid}/docking").json()["runs"] == []
    assert client.get("/api/docking/runs/123").status_code == 404

    # seed a run + pose directly (no engine) and read it back
    conn = store.connect(os.environ["POCKETMERE_DB"])
    run_id = store.create_docking_run(
        conn, target_id=tid, structure_id=sid, pocket_id=pid,
        ligand_source="smiles", ligand_ref="CCO",
        engine_name="vina", engine_version="1.2.5", engine_tier="L",
        box_center=(0.0, 0.0, 0.0), box_size=(22.0, 22.0, 22.0),
        exhaustiveness=8, num_modes=9, energy_range=3.0, seed=42,
        params={"seed": 42}, status="ok",
    )
    store.add_docking_pose(conn, run_id, mode_rank=1, affinity_kcal_mol=-7.5)
    conn.close()

    got = client.get(f"/api/docking/runs/{run_id}").json()
    assert got["status"] == "ok" and got["engine_version"] == "1.2.5"
    assert got["poses"][0]["affinity_kcal_mol"] == -7.5
    assert len(client.get(f"/api/targets/{tid}/docking").json()["runs"]) == 1


@pytest.mark.skipif(not os.environ.get("POCKETMERE_RUN_LIVE"),
                    reason="live dock (engine + network); set POCKETMERE_RUN_LIVE=1")
def test_live_dock_into_pocket(client):
    """Import the AR anchor, auto-box its pocket, dock testosterone into it."""
    imp = client.post("/api/targets/import",
                      json={"chembl_target_id": "CHEMBL2095943", "pdb_id": "2AM9",
                            "max_ligands": 5})
    # (CHEMBL id here is illustrative; the import endpoint resolves/validates it)
    assert imp.status_code in (200, 502)
    if imp.status_code == 502:
        pytest.skip("import unavailable in this environment")
    tid = imp.json()["target_id"]
    bundle = client.get(f"/api/targets/{tid}").json()
    pocket_id = bundle["pockets"][0]["id"]
    r = client.post(f"/api/targets/{tid}/dock",
                    json={"pocket_id": pocket_id, "ligand_source": "smiles",
                          "ligand_ref": "C[C@]12CC[C@H]3[C@H]([C@@H]1CC[C@@H]2O)CCC4=CC(=O)CC[C@]34C",
                          "exhaustiveness": 4, "num_modes": 3, "timeout_s": 300})
    body = r.json()
    assert r.status_code == 200 and body["status"] == "ok"
    assert body["poses"] and body["poses"][0]["affinity_kcal_mol"] < 0

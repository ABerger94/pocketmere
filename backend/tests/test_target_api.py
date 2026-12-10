"""M3-4: target-library API endpoints (no network; seeded via the store)."""

from __future__ import annotations

import os

from pocketmere import store


def _seed_target(db_path: str):
    conn = store.connect(db_path)
    tid, _ = store.upsert_target(
        conn, chembl_target_id="CHEMBL1856", uniprot_accession="P31213",
        pref_name="3-oxo-5-alpha-steroid 4-dehydrogenase 2", organism="Homo sapiens",
        target_type="SINGLE PROTEIN", cache_dir="targets/CHEMBL1856",
    )
    sid = store.add_structure(
        conn, tid, source="PDB", source_id="7BW1", file_format="mmcif",
        cache_path="targets/CHEMBL1856/structures/7BW1.cif", sha256="deadbeef",
        title="5AR2 + finasteride", method="X-RAY DIFFRACTION", resolution=2.8,
        retrieved_at="2026-12-10T00:00:00Z",
    )
    store.add_ligand(conn, tid, {"pref_name": "co-crystal NDX", "is_cocrystal": True,
                                 "pdb_ligand_code": "NDX"})
    conn.close()
    return tid, sid


def test_targets_empty(client):
    r = client.get("/api/targets")
    assert r.status_code == 200 and r.json()["targets"] == []


def test_target_404(client):
    assert client.get("/api/targets/999").status_code == 404


def test_import_requires_an_identifier(client):
    r = client.post("/api/targets/import", json={"max_ligands": 10})
    assert r.status_code == 422


def test_get_target_and_add_manual_pocket(client):
    tid, sid = _seed_target(os.environ["POCKETMERE_DB"])

    got = client.get(f"/api/targets/{tid}")
    assert got.status_code == 200
    body = got.json()
    assert body["target"]["chembl_target_id"] == "CHEMBL1856"
    assert body["target"]["review_state"] == "unreviewed"
    assert any(l["is_cocrystal"] for l in body["ligands"])
    # structure is listed but its file is not in this test's cache
    assert body["structures"][0]["cached"] is False

    # cached-miss structure fetch fails loudly, not with fabricated bytes
    assert client.get(f"/api/targets/{tid}/structure/{sid}").status_code == 404

    # manual pocket (box) can be added and comes back on reload
    box = {"center": [1.0, 2.0, 3.0], "size": [12.0, 12.0, 12.0]}
    r = client.post(f"/api/targets/{tid}/pockets",
                    json={"structure_id": sid, "kind": "manual_box",
                          "definition": box, "derived_from": "manual"})
    assert r.status_code == 200 and "pocket_id" in r.json()
    pockets = client.get(f"/api/targets/{tid}").json()["pockets"]
    assert pockets[0]["definition"]["center"] == [1.0, 2.0, 3.0]
    assert pockets[0]["derived_from"] == "manual"


def test_pocket_rejects_foreign_structure(client):
    tid, sid = _seed_target(os.environ["POCKETMERE_DB"])
    r = client.post(f"/api/targets/{tid}/pockets",
                    json={"structure_id": 9999, "kind": "manual_box",
                          "definition": {"center": [0, 0, 0], "size": [1, 1, 1]}})
    assert r.status_code == 404

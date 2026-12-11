"""M5 ranking + report (DR-0012): ordering honesty, flags, language rule."""

from __future__ import annotations

from pocketmere import disclaimers, ranking, store


def _target(conn):
    tid, _ = store.upsert_target(
        conn, chembl_target_id="CHEMBL1856", uniprot_accession="P31213",
        pref_name="3-oxo-5-alpha-steroid 4-dehydrogenase 2",
        organism="Homo sapiens", target_type="SINGLE PROTEIN",
        cache_dir="targets/CHEMBL1856",
    )
    sid = store.add_structure(
        conn, tid, source="PDB", source_id="7BW1", file_format="mmcif",
        cache_path="targets/CHEMBL1856/structures/7BW1.cif", sha256="x" * 64,
        title=None, method=None, resolution=None, retrieved_at="2026-12-11T00:00:00Z",
    )
    pid = store.add_pocket(
        conn, tid, sid, kind="ligand_box",
        definition={"center": [0, 0, 0], "size": [20, 20, 20]},
        derived_from="cocrystal:NDX",
    )
    return tid, sid, pid


def _dock(conn, tid, sid, pid, smiles, affinities, *, exhaustiveness=8, status="ok"):
    run_id = store.create_docking_run(
        conn, target_id=tid, structure_id=sid, pocket_id=pid,
        ligand_source="smiles", ligand_ref=smiles,
        engine_name="vina", engine_version="1.2.5", engine_tier="L",
        box_center=(0, 0, 0), box_size=(20, 20, 20),
        exhaustiveness=exhaustiveness, num_modes=len(affinities),
        energy_range=3.0, seed=42, params={}, status=status,
        status_detail=None if status == "ok" else "prep failed (test)",
    )
    for i, aff in enumerate(affinities, start=1):
        store.add_docking_pose(conn, run_id, mode_rank=i, affinity_kcal_mol=aff)
    return run_id


def test_thin_support_does_not_outrank_robust(tmp_db):
    tid, sid, pid = _target(tmp_db)
    # Robust: two runs, best -9.0. Thin: one low-exhaustiveness run, best -11.0.
    _dock(tmp_db, tid, sid, pid, "CCO", [-9.0, -8.5])
    _dock(tmp_db, tid, sid, pid, "CCO", [-8.8, -8.4])
    _dock(tmp_db, tid, sid, pid, "CCC", [-11.0, -7.0], exhaustiveness=4)
    data = ranking.rank_candidates(tmp_db, tid)
    labels = [c["label"] for c in data["candidates"]]
    assert labels == ["CCO", "CCC"]
    thin = data["candidates"][1]
    assert thin["support_class"] == "thin"
    assert thin["explanation"] and "support class" in thin["explanation"]
    # Components reported individually; no composite score field.
    assert thin["best_affinity_kcal_mol"] == -11.0
    assert thin["uncertainty_kcal_mol"] == 1.5  # pose spread 4.0 capped 3.0, /2
    assert "composite" not in thin and "score" not in thin


def test_uncertainty_penalty_orders_within_class(tmp_db):
    tid, sid, pid = _target(tmp_db)
    _dock(tmp_db, tid, sid, pid, "CCO", [-10.0, -7.2])   # spread 2.8 -> unc 1.4, adj -8.6
    _dock(tmp_db, tid, sid, pid, "CCC", [-9.5, -9.4])    # spread 0.1 -> unc 0.05, adj -9.45
    data = ranking.rank_candidates(tmp_db, tid)
    assert [c["label"] for c in data["candidates"]] == ["CCC", "CCO"]
    demoted = data["candidates"][1]
    assert demoted["explanation"] and "uncertainty penalty" in demoted["explanation"]


def test_unranked_candidate_listed_without_score(tmp_db):
    tid, sid, pid = _target(tmp_db)
    _dock(tmp_db, tid, sid, pid, "CCO", [], status="prep_failed")
    data = ranking.rank_candidates(tmp_db, tid)
    cand = data["candidates"][0]
    assert cand["support_class"] == "unranked"
    assert cand["rank"] is None
    assert cand["best_affinity_kcal_mol"] is None
    assert cand["failed_runs"][0]["status"] == "prep_failed"


def test_measured_activity_and_admet_flags(tmp_db):
    from pocketmere.service import import_molecule

    tid, sid, pid = _target(tmp_db)
    mol = import_molecule(tmp_db, "smiles", "CC(=O)Oc1ccccc1C(=O)O", "aspirin-like")
    store.add_ligand(tmp_db, tid, {
        "chembl_molecule_id": "CHEMBL25", "smiles": mol["canonical_smiles"],
        "pref_name": "ASPIRIN", "activity_type": "IC50", "activity_value": 42.0,
        "activity_unit": "nM", "assay_chembl_id": "CHEMBL1",
        "is_cocrystal": 0, "pdb_ligand_code": None,
        "retrieved_at": "2026-12-11T00:00:00Z",
    })
    run_id = store.add_run(tmp_db, kind="admet", params={}, molecule_id=mol["id"])
    store.add_prediction(tmp_db, run_id, mol["id"], {
        "endpoint": "herg", "value": 0.83, "unit": "probability(blocker)",
        "model_name": "baseline-rf", "model_version": "test",
        "uncertainty": 0.05, "uncertainty_kind": "tree_variance",
    })
    _dock(tmp_db, tid, sid, pid, mol["canonical_smiles"], [-8.0, -7.9])
    data = ranking.rank_candidates(tmp_db, tid)
    cand = data["candidates"][0]
    assert cand["support_class"] == "measured"
    assert cand["measured_activity"]["activity_value"] == 42.0
    assert cand["molecule_matched"] is True
    assert any(f["kind"] == "admet_herg" for f in cand["flags"])
    assert cand["admet_status"] == "computed"


def test_missing_admet_is_missing_evidence(tmp_db):
    tid, sid, pid = _target(tmp_db)
    _dock(tmp_db, tid, sid, pid, "CCO", [-8.0, -7.9])
    cand = ranking.rank_candidates(tmp_db, tid)["candidates"][0]
    assert "missing evidence" in cand["admet_status"]
    assert cand["flags"] == []


def test_report_content_and_language_rule(tmp_db):
    tid, sid, pid = _target(tmp_db)
    _dock(tmp_db, tid, sid, pid, "CCO", [-9.0, -8.5])
    _dock(tmp_db, tid, sid, pid, "CCC", [], status="timeout")
    md = ranking.render_report(tmp_db, tid)
    assert disclaimers.NON_CLAIMS in md
    assert "## Methods" in md and "## Ranked candidates" in md
    assert "Unranked candidates" in md and "No score is reported" in md
    assert disclaimers.find_unnegated_claims(md) == []


def test_ranking_api_and_report_endpoint(client):
    # Seed a target + dock directly in the app DB via the API-visible store.
    from pocketmere.app import app

    conn = app.state.conn
    tid, sid, pid = _target(conn)
    _dock(conn, tid, sid, pid, "CCO", [-9.0, -8.5])
    res = client.get(f"/api/targets/{tid}/ranking")
    assert res.status_code == 200
    body = res.json()
    assert body["candidates"][0]["best_affinity_kcal_mol"] == -9.0
    assert body["disclaimer"] == disclaimers.NON_CLAIMS
    res = client.get(f"/api/targets/{tid}/report.md")
    assert res.status_code == 200
    assert "text/markdown" in res.headers["content-type"]
    assert disclaimers.find_unnegated_claims(res.text) == []
    assert client.get("/api/targets/9999/ranking").status_code == 404
    assert client.get("/api/targets/9999/report.md").status_code == 404


def _add_admet(conn, mol_id, endpoints):
    run_id = store.add_run(conn, kind="admet", params={}, molecule_id=mol_id)
    for ep in endpoints:
        store.add_prediction(conn, run_id, mol_id, {
            "endpoint": ep, "value": 0.1, "unit": "test",
            "model_name": "baseline-rf", "model_version": "test",
            "uncertainty": 0.05, "uncertainty_kind": "tree_variance",
        })


def test_admet_does_not_raise_binding_support(tmp_db):
    """DR-0014 regression: 1 ok run + full ADMET is moderate, not robust."""
    from pocketmere.service import import_molecule

    tid, sid, pid = _target(tmp_db)
    mol = import_molecule(tmp_db, "smiles", "CCO", "ethanol")
    _add_admet(tmp_db, mol["id"], ["solubility", "caco2", "herg", "ames"])
    _dock(tmp_db, tid, sid, pid, mol["canonical_smiles"], [-9.0, -8.5])
    cand = ranking.rank_candidates(tmp_db, tid)["candidates"][0]
    assert cand["support_class"] == "moderate"
    assert cand["property_coverage"]["status"] == "complete"
    assert cand["property_coverage"]["n_present"] == 4


def test_replicated_docking_is_robust_without_admet(tmp_db):
    tid, sid, pid = _target(tmp_db)
    _dock(tmp_db, tid, sid, pid, "CCO", [-9.0, -8.5])
    _dock(tmp_db, tid, sid, pid, "CCO", [-8.8, -8.4])
    cand = ranking.rank_candidates(tmp_db, tid)["candidates"][0]
    assert cand["support_class"] == "robust"
    assert cand["property_coverage"]["status"] == "missing"
    assert cand["property_coverage"]["endpoints_missing"] == [
        "solubility", "caco2", "herg", "ames"]


def test_property_coverage_partial_and_ordering_unaffected(tmp_db):
    """ADMET completeness must not reorder candidates (DR-0014)."""
    from pocketmere.service import import_molecule

    tid, sid, pid = _target(tmp_db)
    # Worse affinity but full ADMET vs better affinity, no ADMET; same class.
    mol = import_molecule(tmp_db, "smiles", "CCC", "propane")
    _add_admet(tmp_db, mol["id"], ["herg"])
    _dock(tmp_db, tid, sid, pid, mol["canonical_smiles"], [-8.0, -7.9])
    _dock(tmp_db, tid, sid, pid, "CCO", [-10.0, -9.9])
    data = ranking.rank_candidates(tmp_db, tid)
    assert [c["label"] for c in data["candidates"]] == ["CCO", "propane"]
    partial = data["candidates"][1]
    assert partial["support_class"] == "moderate"
    assert partial["property_coverage"]["status"] == "partial"
    assert partial["property_coverage"]["endpoints_present"] == ["herg"]
    md = ranking.render_report(tmp_db, tid)
    assert "property coverage: partial" in md
    assert disclaimers.find_unnegated_claims(md) == []

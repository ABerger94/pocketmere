from __future__ import annotations


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["rdkit_version"]
    assert "hypothesis machine" in body["disclaimer"]


def test_seeds(client):
    r = client.get("/api/seeds")
    assert r.status_code == 200
    names = r.json()["names"]
    assert "aspirin" in names and "caffeine" in names


def test_import_by_smiles_and_fetch(client):
    r = client.post("/api/molecules", json={"kind": "smiles", "value": "CC(=O)Oc1ccccc1C(=O)O", "name": "aspirin"})
    assert r.status_code == 200, r.text
    mol = r.json()
    assert mol["formula"] == "C9H8O4"
    assert mol["created"] is True
    # Every descriptor is labelled.
    for d in mol["descriptors"]:
        assert d["model_name"] and d["model_version"] and d["unit"]

    got = client.get(f"/api/molecules/{mol['id']}")
    assert got.status_code == 200
    assert got.json()["id"] == mol["id"]


def test_import_by_name(client):
    r = client.post("/api/molecules", json={"kind": "name", "value": "caffeine"})
    assert r.status_code == 200, r.text
    assert r.json()["formula"] == "C8H10N4O2"
    assert r.json()["source_ref"].startswith("ChEMBL:")


def test_unknown_name_rejected(client):
    r = client.post("/api/molecules", json={"kind": "name", "value": "no-such-drug-123"})
    assert r.status_code == 422
    assert "M3" in r.json()["detail"]


def test_bad_smiles_rejected(client):
    r = client.post("/api/molecules", json={"kind": "smiles", "value": "nonsense((("})
    assert r.status_code == 422


def test_svg_and_mol3d_endpoints(client):
    mol = client.post("/api/molecules", json={"kind": "smiles", "value": "c1ccccc1"}).json()
    svg = client.get(f"/api/molecules/{mol['id']}/svg")
    assert svg.status_code == 200
    assert svg.headers["content-type"].startswith("image/svg+xml")
    assert "<svg" in svg.text

    mol3d = client.get(f"/api/molecules/{mol['id']}/mol3d")
    assert mol3d.status_code == 200
    assert "V2000" in mol3d.text or "V3000" in mol3d.text


def test_list_after_imports(client):
    client.post("/api/molecules", json={"kind": "name", "value": "aspirin"})
    client.post("/api/molecules", json={"kind": "name", "value": "caffeine"})
    r = client.get("/api/molecules")
    assert r.status_code == 200
    assert len(r.json()) >= 2


def test_404_for_missing(client):
    assert client.get("/api/molecules/99999").status_code == 404


def test_admet_backends_listed(client):
    r = client.get("/api/admet/backends")
    assert r.status_code == 200
    body = r.json()
    names = {b["name"] for b in body["backends"]}
    assert "baseline" in names
    assert {e["key"] for e in body["all_endpoints"]} == {"solubility", "caco2", "herg", "ames"}
    assert "model estimates" in body["note"]


def test_admet_compute_contract(client):
    mol = client.post("/api/molecules", json={"kind": "name", "value": "aspirin"}).json()
    r = client.post(f"/api/molecules/{mol['id']}/admet?backend=baseline")
    assert r.status_code == 200
    body = r.json()
    assert "ready" in body
    if body["ready"]:
        assert body["predictions"], "ready backend should return predictions"
        for p in body["predictions"]:
            # every ADMET number labelled with model, training split, uncertainty, applicability
            assert p["model_name"] and p["model_version"] and p["training_data"]
            assert p["uncertainty_kind"] and p["applicability"] in {
                "in_domain", "near_domain", "out_of_domain"
            }
        # stored and retrievable
        got = client.get(f"/api/molecules/{mol['id']}/admet").json()
        assert len(got["predictions"]) == len(body["predictions"])
    else:
        assert "train-admet" in body["note"]


def test_admet_missing_molecule(client):
    assert client.post("/api/molecules/99999/admet").status_code == 404

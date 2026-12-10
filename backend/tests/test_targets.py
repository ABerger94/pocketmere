"""M3-2: structure parsing, caching, and offline import orchestration.

Network is never touched here: geometry is pure, the gemmi parse uses a
structure built in-process, and the import test runs fully offline against a
seeded cache. The real networked import (PDB 7BW1 / CHEMBL1856) is exercised
separately as the M3 exit evidence.
"""

from __future__ import annotations

import json
import os

import pytest

from pocketmere import store
from pocketmere.targets import service, sources, structure


# --------------------------------------------------------------------------- #
# Pure geometry
# --------------------------------------------------------------------------- #

def test_bounding_box_center_size_and_padding():
    coords = [(0.0, 0.0, 0.0), (2.0, 4.0, 6.0)]
    box = structure.bounding_box(coords, padding=1.0)
    assert box["center"] == [1.0, 2.0, 3.0]
    assert box["size"] == [4.0, 6.0, 8.0]          # extent + 2*padding
    assert box["min"] == [0.0, 0.0, 0.0] and box["max"] == [2.0, 4.0, 6.0]
    assert box["padding"] == 1.0


def test_bounding_box_empty_raises():
    with pytest.raises(ValueError):
        structure.bounding_box([])


# --------------------------------------------------------------------------- #
# gemmi parse: ligand selection + box
# --------------------------------------------------------------------------- #

def _write_test_pdb(path) -> None:
    import gemmi
    st = gemmi.Structure()
    model = gemmi.Model("1")
    chain = gemmi.Chain("A")

    def hetres(name, atoms):
        res = gemmi.Residue()
        res.name = name
        res.het_flag = "H"
        for i, (x, y, z) in enumerate(atoms):
            a = gemmi.Atom()
            a.name = f"{name[:1]}{i}"
            a.element = gemmi.Element("C")
            a.pos = gemmi.Position(x, y, z)
            res.add_atom(a)
        return res

    # A real ligand (10 atoms), plus water and sulfate that must be excluded.
    lig_atoms = [(10 + i * 0.5, 10.0, 10.0) for i in range(10)]
    chain.add_residue(hetres("LIG", lig_atoms))
    chain.add_residue(hetres("HOH", [(0.0, 0.0, 0.0)]))
    chain.add_residue(hetres("SO4", [(5.0, 5.0, 5.0)] * 5))
    model.add_chain(chain)
    st.add_model(model)
    st.write_pdb(str(path))


def test_ligand_instances_excludes_water_and_additives(tmp_path):
    p = tmp_path / "toy.pdb"
    _write_test_pdb(p)
    ligs = structure.ligand_instances(p)
    codes = {l.code for l in ligs}
    assert "LIG" in codes
    assert "HOH" not in codes and "SO4" not in codes
    assert ligs[0].code == "LIG"  # largest first


def test_cocrystal_box_from_largest_ligand(tmp_path):
    p = tmp_path / "toy.pdb"
    _write_test_pdb(p)
    box = structure.cocrystal_box(p, fmt="pdb")
    assert box is not None
    assert box["ligand_code"] == "LIG"
    assert box["derived_from"] == "cocrystal:LIG"
    # x spans 10..14.5 -> size 4.5 + 2*padding(4)=12.5; y,z are points -> 8.0
    assert box["size"][1] == 8.0 and box["size"][2] == 8.0


def test_cocrystal_box_none_when_apo(tmp_path):
    import gemmi
    st = gemmi.Structure()
    st.add_model(gemmi.Model("1"))
    p = tmp_path / "apo.pdb"
    st.write_pdb(str(p))
    assert structure.cocrystal_box(p, fmt="pdb") is None


# --------------------------------------------------------------------------- #
# Caching
# --------------------------------------------------------------------------- #

def test_cached_get_reads_cache_without_network(tmp_path):
    cache = tmp_path / "x.json"
    cache.write_bytes(b'{"hello": 1}')
    f = sources.cached_get("https://example.invalid/x", cache, offline=True)
    assert f.from_cache is True and json.loads(f.data)["hello"] == 1
    assert f.sha256  # hashed


def test_cached_get_offline_miss_raises(tmp_path):
    with pytest.raises(sources.OfflineCacheMiss):
        sources.cached_get("https://example.invalid/y", tmp_path / "missing.json", offline=True)


# --------------------------------------------------------------------------- #
# Offline import orchestration (seeded cache, no network)
# --------------------------------------------------------------------------- #

@pytest.fixture()
def seeded_home(tmp_path, monkeypatch):
    monkeypatch.setenv("POCKETMERE_HOME", str(tmp_path))
    from pocketmere import config
    cdir = config.targets_cache_dir() / "CHEMBL1856"
    cdir.mkdir(parents=True, exist_ok=True)
    (cdir / "chembl_target.json").write_text(json.dumps({
        "target_chembl_id": "CHEMBL1856",
        "pref_name": "3-oxo-5-alpha-steroid 4-dehydrogenase 2",
        "organism": "Homo sapiens", "target_type": "SINGLE PROTEIN",
        "target_components": [{"accession": "P31213"}],
    }))
    (cdir / "ligands.json").write_text(json.dumps({"activities": [
        {"molecule_chembl_id": "CHEMBL710", "canonical_smiles": "CC(=O)...",
         "molecule_pref_name": "FINASTERIDE", "standard_type": "IC50",
         "standard_value": "7.0", "standard_units": "nM", "assay_chembl_id": "CHEMBL_X"},
        {"molecule_chembl_id": "CHEMBL999", "canonical_smiles": "CCO",
         "standard_type": "Ki", "standard_value": "bad", "standard_units": "nM",
         "assay_chembl_id": "CHEMBL_Y"},
    ]}))
    return tmp_path


def test_import_target_offline_from_cache(seeded_home, tmp_db):
    res = service.import_target(tmp_db, chembl_target_id="CHEMBL1856", offline=True)
    assert res["created"] is True
    assert res["fields"]["uniprot_accession"] == "P31213"
    assert res["n_ligands"] == 2
    ligs = store.ligands_for_target(tmp_db, res["target_id"])
    fin = [l for l in ligs if l["chembl_molecule_id"] == "CHEMBL710"][0]
    assert fin["activity_type"] == "IC50" and fin["activity_value"] == 7.0 and fin["activity_unit"] == "nM"
    # unparseable activity value stored as NULL, not invented
    bad = [l for l in ligs if l["chembl_molecule_id"] == "CHEMBL999"][0]
    assert bad["activity_value"] is None
    # second import dedupes (no re-fetch, no duplicate ligands)
    res2 = service.import_target(tmp_db, chembl_target_id="CHEMBL1856", offline=True)
    assert res2["created"] is False
    assert len(store.ligands_for_target(tmp_db, res["target_id"])) == 2

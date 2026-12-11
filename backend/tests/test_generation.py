"""M6 generation (DR-0013): Tier L enumerator, REINVENT4 Tier P contract,
model-output label propagation through API / ranking / report, language rule."""

from __future__ import annotations

import os
import stat
import sys

import pytest
from rdkit import Chem

from pocketmere import disclaimers, ranking, store
from pocketmere.generation.analog import AnalogEnumerator
from pocketmere.generation.base import (
    GenerationParams,
    GeneratorUnavailable,
    InvalidSeed,
)
from pocketmere.generation.reinvent4 import Reinvent4Generator, parse_output_csv
from pocketmere.generation.service import run_generation
from pocketmere.service import import_molecule

FINASTERIDE = (
    "CC(C)(C)NC(=O)[C@H]1CC[C@H]2[C@@H]3CC[C@H]4NC(=O)C=C[C@]4(C)[C@H]3CC[C@]12C"
)
ASPIRIN = "CC(=O)Oc1ccccc1C(=O)O"


# --------------------------------------------------------------------------- #
# Tier L enumerator
# --------------------------------------------------------------------------- #

def test_enumerator_valid_unique_labelled():
    gen = AnalogEnumerator()
    result = gen.generate(FINASTERIDE, GenerationParams(count=24, seed=42))
    assert result.status == "ok"
    assert len(result.candidates) == 24
    smiles = [c.smiles for c in result.candidates]
    assert len(set(smiles)) == len(smiles)  # unique
    seed_canonical = Chem.MolToSmiles(Chem.MolFromSmiles(FINASTERIDE))
    assert seed_canonical not in smiles  # seed itself excluded
    for cand in result.candidates:
        mol = Chem.MolFromSmiles(cand.smiles)
        assert mol is not None and len(Chem.GetMolFrags(mol)) == 1
        assert all(a.GetNumRadicalElectrons() == 0 for a in mol.GetAtoms())
        assert cand.transformation and "at atom" in cand.transformation
        assert cand.parent_smiles == seed_canonical
        assert cand.similarity_to_seed is not None
        assert 0.0 < cand.similarity_to_seed <= 1.0


def test_enumerator_reproducible_by_seed():
    gen = AnalogEnumerator()
    a = gen.generate(ASPIRIN, GenerationParams(count=20, seed=7))
    b = gen.generate(ASPIRIN, GenerationParams(count=20, seed=7))
    assert [c.smiles for c in a.candidates] == [c.smiles for c in b.candidates]


def test_enumerator_count_and_time_budgets():
    gen = AnalogEnumerator()
    capped = gen.generate(FINASTERIDE, GenerationParams(count=500, seed=42))
    assert len(capped.candidates) <= 100  # hard cap clamped
    tiny = gen.generate(FINASTERIDE, GenerationParams(count=24, seed=42,
                                                      time_budget_s=0.0001))
    # Budget is checked during enumeration; either partial or a small pool
    # completed before the first check — never a hang, never over count.
    assert tiny.status in ("partial_budget", "ok", "empty")
    assert len(tiny.candidates) <= 24


def test_enumerator_invalid_seed():
    gen = AnalogEnumerator()
    with pytest.raises(InvalidSeed):
        gen.generate("not-a-smiles!!", GenerationParams())
    with pytest.raises(InvalidSeed):
        gen.generate("CCO.CCO", GenerationParams())  # multi-fragment
    with pytest.raises(InvalidSeed):
        gen.generate("C" * 3000, GenerationParams())  # over length cap


def test_enumerator_empty_result_is_honest():
    # Methane: no transformation sites pass the filters.
    result = AnalogEnumerator().generate("C", GenerationParams())
    assert result.status == "empty"
    assert result.candidates == []
    assert result.detail


# --------------------------------------------------------------------------- #
# REINVENT4 Tier P contract
# --------------------------------------------------------------------------- #

def test_reinvent4_absent_reports_plainly(monkeypatch):
    monkeypatch.delenv("POCKETMERE_REINVENT4", raising=False)
    monkeypatch.delenv("POCKETMERE_REINVENT4_MODEL", raising=False)
    monkeypatch.setenv("PATH", "/nonexistent")
    gen = Reinvent4Generator()
    avail = gen.availability()
    assert avail["available"] is False
    assert "not found" in avail["reason"]
    assert avail["tier"] == "P"
    with pytest.raises(GeneratorUnavailable):
        gen.generate(FINASTERIDE, GenerationParams())


def test_reinvent4_fake_executable_contract(tmp_path, monkeypatch):
    # Cross-platform fake: a Python script doing the same job as the old
    # /bin/sh version (which Windows cannot execute — ASUS failure
    # 2026-12-11). On Windows a .bat wrapper invokes the interpreter,
    # since CreateProcess cannot run a bare script path.
    script = tmp_path / "fake_reinvent.py"
    script.write_text(
        "import re, sys\n"
        "cfg = open(sys.argv[1]).read()\n"
        "out = re.search(r'output_file\\s*=\\s*\"(.*?)\"', cfg).group(1)\n"
        "open(out, 'w').write('SMILES,Score\\nCCO,0.5\\nnot-valid,0.1\\nCCO,0.4\\nCCC,0.3\\n')\n"
    )
    if sys.platform == "win32":
        fake = tmp_path / "reinvent.bat"
        fake.write_text(f'@"{sys.executable}" "{script}" %*\r\n')
    else:
        fake = tmp_path / "reinvent"
        fake.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n')
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    model = tmp_path / "prior.model"
    model.write_bytes(b"fake")
    monkeypatch.setenv("POCKETMERE_REINVENT4", str(fake))
    monkeypatch.setenv("POCKETMERE_REINVENT4_MODEL", str(model))
    monkeypatch.setenv("POCKETMERE_HOME", str(tmp_path))

    gen = Reinvent4Generator()
    assert gen.availability()["available"] is True
    result = gen.generate(ASPIRIN, GenerationParams(count=10, seed=1,
                                                    time_budget_s=10))
    assert result.status == "ok"
    # invalid row dropped+counted, duplicate dropped+counted, none repaired
    assert [c.smiles for c in result.candidates] == ["CCO", "CCC"]
    assert result.rejected.get("invalid_smiles") == 1
    assert result.rejected.get("duplicate") == 1
    assert all("REINVENT4" in c.transformation for c in result.candidates)


def test_reinvent4_csv_parser_no_smiles_column():
    candidates, rejected = parse_output_csv("foo,bar\n1,2\n", ASPIRIN)
    assert candidates == []
    assert rejected == {"no_smiles_column": 1}


# --------------------------------------------------------------------------- #
# Service + persistence + labels
# --------------------------------------------------------------------------- #

def test_run_generation_persists_labelled_candidates(tmp_db, monkeypatch, tmp_path):
    monkeypatch.setenv("POCKETMERE_HOME", str(tmp_path))
    run = run_generation(tmp_db, seed_smiles=FINASTERIDE, count=10, seed=42)
    assert run["status"] == "ok"
    assert run["generator_name"] == "analog-enumerator"
    assert run["generator_tier"] == "L"
    assert run["is_model_output"] is True
    assert len(run["candidates"]) == 10
    for cand in run["candidates"]:
        assert cand["is_model_output"] is True
        assert cand["molecule_source_label"] == "model-output:analog-enumerator"
        mol = store.get_molecule(tmp_db, cand["molecule_id"])
        assert mol["is_model_output"] is True
        assert mol["generation"]["generator_name"] == "analog-enumerator"
        assert mol["generation"]["run_id"] == run["id"]
        assert mol["generation"]["seed"] == 42


def test_label_survives_dedupe(tmp_db, monkeypatch, tmp_path):
    monkeypatch.setenv("POCKETMERE_HOME", str(tmp_path))
    # Pre-import one structure the enumerator will also propose.
    first = run_generation(tmp_db, seed_smiles=ASPIRIN, count=5, seed=3)
    existing_id = first["candidates"][0]["molecule_id"]
    # Second run proposes the same structures; dedupe onto existing rows,
    # but the new candidate rows still carry the model-output label.
    second = run_generation(tmp_db, seed_smiles=ASPIRIN, count=5, seed=3)
    assert second["candidates"][0]["molecule_id"] == existing_id
    assert second["candidates"][0]["is_model_output"] is True
    assert second["candidates"][0]["is_novel_vs_library"] is False


def test_generated_candidate_flows_through_ranking_and_report(tmp_db, monkeypatch, tmp_path):
    monkeypatch.setenv("POCKETMERE_HOME", str(tmp_path))
    run = run_generation(tmp_db, seed_smiles=FINASTERIDE, count=5, seed=42)
    cand = run["candidates"][0]

    tid, _ = store.upsert_target(
        tmp_db, chembl_target_id="CHEMBL1856", uniprot_accession="P31213",
        pref_name="3-oxo-5-alpha-steroid 4-dehydrogenase 2",
        organism="Homo sapiens", target_type="SINGLE PROTEIN",
        cache_dir="targets/CHEMBL1856",
    )
    sid = store.add_structure(
        tmp_db, tid, source="PDB", source_id="7BW1", file_format="mmcif",
        cache_path="targets/CHEMBL1856/structures/7BW1.cif", sha256="x" * 64,
        title=None, method=None, resolution=None,
        retrieved_at="2026-12-11T00:00:00Z",
    )
    pid = store.add_pocket(
        tmp_db, tid, sid, kind="ligand_box",
        definition={"center": [0, 0, 0], "size": [20, 20, 20]},
        derived_from="cocrystal:NDX",
    )
    dock_id = store.create_docking_run(
        tmp_db, target_id=tid, structure_id=sid, pocket_id=pid,
        ligand_source="library", ligand_ref=str(cand["molecule_id"]),
        engine_name="vina", engine_version="1.2.5", engine_tier="L",
        box_center=(0, 0, 0), box_size=(20, 20, 20),
        exhaustiveness=8, num_modes=2, energy_range=3.0, seed=42,
        params={}, status="ok",
    )
    store.add_docking_pose(tmp_db, dock_id, mode_rank=1, affinity_kcal_mol=-10.1)
    store.add_docking_pose(tmp_db, dock_id, mode_rank=2, affinity_kcal_mol=-9.8)

    data = ranking.rank_candidates(tmp_db, tid)
    ranked = data["candidates"][0]
    assert ranked["is_model_output"] is True
    assert ranked["generation"]["generator_name"] == "analog-enumerator"
    assert ranked["generation"]["run_id"] == run["id"]
    # Generation alone never grants measured support.
    assert ranked["support_class"] in ("moderate", "robust", "thin")

    report = ranking.render_report(tmp_db, tid)
    assert "model output" in report
    assert "analog-enumerator" in report
    assert disclaimers.find_unnegated_claims(report) == []


def test_non_generated_molecule_has_no_label(tmp_db):
    mol = import_molecule(tmp_db, "smiles", ASPIRIN, "aspirin")
    assert mol["is_model_output"] is False
    assert mol["generation"] is None


# --------------------------------------------------------------------------- #
# API
# --------------------------------------------------------------------------- #

def test_generation_api(client):
    r = client.get("/api/generation/generators")
    assert r.status_code == 200
    gens = {g["name"]: g for g in r.json()["generators"]}
    assert gens["analog-enumerator"]["available"] is True
    assert gens["analog-enumerator"]["tier"] == "L"
    assert gens["reinvent4"]["tier"] == "P"

    r = client.post("/api/generation/runs", json={
        "seed_smiles": FINASTERIDE, "count": 6, "seed": 42,
    })
    assert r.status_code == 200, r.text
    run = r.json()
    assert run["status"] == "ok"
    assert len(run["candidates"]) == 6
    assert all(c["is_model_output"] for c in run["candidates"])

    r = client.get(f"/api/generation/runs/{run['id']}")
    assert r.status_code == 200
    assert len(r.json()["candidates"]) == 6

    r = client.get("/api/generation/runs")
    assert r.status_code == 200
    assert len(r.json()["runs"]) == 1

    # Molecule API carries the label too.
    mol_id = run["candidates"][0]["molecule_id"]
    r = client.get(f"/api/molecules/{mol_id}")
    assert r.status_code == 200
    assert r.json()["is_model_output"] is True
    assert r.json()["generation"]["generator_name"] == "analog-enumerator"


def test_generation_api_errors(client, monkeypatch):
    r = client.post("/api/generation/runs", json={"seed_smiles": "bogus!!"})
    assert r.status_code == 422

    r = client.post("/api/generation/runs", json={"seed_molecule_id": 9999})
    assert r.status_code == 404

    monkeypatch.delenv("POCKETMERE_REINVENT4", raising=False)
    monkeypatch.delenv("POCKETMERE_REINVENT4_MODEL", raising=False)
    monkeypatch.setenv("PATH", "/nonexistent")
    r = client.post("/api/generation/runs", json={
        "generator": "reinvent4", "seed_smiles": ASPIRIN,
    })
    assert r.status_code == 503
    assert "REINVENT4" in r.json()["detail"]

    r = client.post("/api/generation/runs", json={
        "seed_smiles": ASPIRIN, "count": 500,
    })
    assert r.status_code == 422  # pydantic cap, never silently clamped at API

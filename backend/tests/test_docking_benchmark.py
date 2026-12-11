"""M4-3: redocking benchmark harness — aggregation, splitting, and a guarded
live redock. Aggregation/splitting tests need no network or binary."""

from __future__ import annotations

import os

import pytest

from pocketmere.docking import benchmark as B
from pocketmere.docking.benchmark import RedockResult


def test_success_rule():
    assert RedockResult("X", "LIG", "ok", rmsd=1.5).success is True
    assert RedockResult("X", "LIG", "ok", rmsd=2.0).success is True
    assert RedockResult("X", "LIG", "ok", rmsd=2.01).success is False
    assert RedockResult("X", "LIG", "prep_failed_receptor").success is False
    assert RedockResult("X", "LIG", "ok", rmsd=None).success is False


def test_split_separates_receptor_and_first_ligand_instance(tmp_path):
    pdb = tmp_path / "toy.pdb"
    pdb.write_text(
        "ATOM      1  N   ALA A   1      0.000   0.000   0.000  1.00  0.00           N\n"
        "ATOM      2  CA  ALA A   1      1.000   0.000   0.000  1.00  0.00           C\n"
        "HETATM    3  C1  LIG A 500      5.000   0.000   0.000  1.00  0.00           C\n"
        "HETATM    4  O1  LIG A 500      6.000   0.000   0.000  1.00  0.00           O\n"
        "HETATM    5  C1  LIG B 500      9.000   0.000   0.000  1.00  0.00           C\n"
        "HETATM    6  O2  HOH A 600      2.000   0.000   0.000  1.00  0.00           O\n"
    )
    receptor_text, lig_lines = B._split(pdb, "LIG")
    assert receptor_text.count("ATOM  ") == 2  # protein kept
    assert "HOH" not in receptor_text          # water not in receptor (HETATM)
    assert len(lig_lines) == 2                 # only the first LIG instance (chain A)
    assert all(" A 500" in l for l in lig_lines)


def test_run_benchmark_aggregates_failures(monkeypatch):
    canned = {
        "A": RedockResult("A", "L1", "ok", rmsd=0.5, top_affinity=-9.0),
        "B": RedockResult("B", "L2", "ok", rmsd=3.1, top_affinity=-8.0),   # over threshold
        "C": RedockResult("C", "L3", "prep_failed_receptor", detail="bad res"),
        "D": RedockResult("D", None, "no_druglike_ligand", detail="fragment"),
    }
    monkeypatch.setattr(B, "redock", lambda pdb_id, engine, **kw: canned[pdb_id])

    class FakeEngine:
        name, version, tier = "vina", "1.2.5", "L"

    out = B.run_benchmark([{"pdb_id": k} for k in "ABCD"], FakeEngine())
    s = out["summary"]
    assert s["attempts"] == 4
    assert s["docked_ok"] == 2            # A, B produced poses
    assert s["success_le_2A"] == 1        # only A within 2.0 Å
    assert s["success_rate_over_all_attempts"] == 0.25  # 1 / 4 attempts
    assert {f["pdb_id"] for f in s["failures"]} == {"C", "D"}  # non-ok enumerated
    assert s["rmsd_min"] == 0.5 and s["rmsd_max"] == 3.1


def _binary_available() -> bool:
    try:
        from pocketmere.docking.engine import ensure_vina_binary
        ensure_vina_binary(offline=True)
        return True
    except Exception:
        return False


@pytest.mark.skipif(not _binary_available(), reason="pinned Vina binary not installed")
@pytest.mark.skipif(not os.environ.get("POCKETMERE_RUN_LIVE"),
                    reason="live redock (network + binary); set POCKETMERE_RUN_LIVE=1 to run")
def test_live_redock_ar_anchor():
    """Live redock of the AR anchor (2AM9/testosterone). Network + binary; opt-in
    via POCKETMERE_RUN_LIVE so the default suite stays offline and fast."""
    from pocketmere.docking.engine import DockParams
    from pocketmere.docking.vina import VinaEngine
    eng = VinaEngine.create(offline=True)
    r = B.redock("2AM9", eng, ligand_code="TES",
                 params=DockParams(exhaustiveness=8, num_modes=9, seed=42, timeout_s=300))
    assert r.status == "ok"
    assert r.rmsd is not None and r.rmsd < 2.0

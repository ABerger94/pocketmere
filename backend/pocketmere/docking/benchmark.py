"""Redocking benchmark harness (M4-3, DR-0011 / design doc §8).

For each complex: fetch the PDB, split the crystallographic ligand from its
receptor, re-dock a *freshly embedded* copy of that ligand into the receptor
(box centered on the crystal ligand), and compute the symmetry-corrected
heavy-atom RMSD of the top pose against the crystal coordinates.

Everything is reported — prep failures, no-pose, timeouts, and RMSD above
threshold are all counted in the denominator. Nothing is cherry-picked.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from rdkit import Chem
from rdkit.Chem import AllChem

from .. import config
from ..targets import sources
from ..targets.structure import bounding_box
from . import prep
from .engine import Box, DockParams, DockingEngine

SUCCESS_RMSD = 2.0  # Å, field-standard redocking success threshold (DR-0011)

# Cofactors / sugars that are HETATM but are not the drug-like ligand of
# interest; skipped by auto-pick so the benchmark docks the actual inhibitor.
_COFACTORS = {
    "HEM", "HEC", "HEME", "NAD", "NAI", "NAP", "NDP", "FAD", "FMN", "ADP", "ATP",
    "AMP", "GDP", "GTP", "COA", "SAM", "SAH", "PLP", "NAG", "BMA", "MAN", "FUC",
    "GAL", "GLC", "U10",
}
_MIN_DRUGLIKE_ATOMS = 10  # skip fragments (e.g. benzamidine) — not drug-like


@dataclass
class RedockResult:
    pdb_id: str
    ligand_code: str | None
    status: str                 # 'ok' | 'prep_failed_*' | 'no_pose' | 'timeout' | 'error' | 'rmsd_atoms_mismatch'
    rmsd: float | None = None
    top_affinity: float | None = None
    n_ligand_atoms: int | None = None
    detail: str | None = None

    @property
    def success(self) -> bool:
        return self.status == "ok" and self.rmsd is not None and self.rmsd <= SUCCESS_RMSD


# --------------------------------------------------------------------------- #
# Structure splitting
# --------------------------------------------------------------------------- #

def _pdb_cache(pdb_id: str) -> Path:
    return config.docking_cache_dir() / "benchmark" / pdb_id.upper()


def fetch_pdb(pdb_id: str, *, offline: bool = False, client=None) -> Path:
    d = _pdb_cache(pdb_id)
    path = d / f"{pdb_id.upper()}.pdb"
    sources.cached_get(sources.rcsb_structure_url(pdb_id, "pdb"), path,
                       offline=offline, client=client)
    return path


def ligand_smiles(code: str, *, offline: bool = False, client=None) -> str:
    cache = config.docking_cache_dir() / "benchmark" / "_chemcomp" / f"{code.upper()}.json"
    f = sources.cached_get(sources.rcsb_chemcomp_url(code), cache, offline=offline, client=client)
    rec = json.loads(f.data).get("rcsb_chem_comp_descriptor", {})
    smi = rec.get("SMILES_stereo") or rec.get("SMILES")
    if not smi:
        raise ValueError(f"No SMILES for ligand {code} in the RCSB chemcomp record")
    return smi


def _split(pdb_path: Path, ligand_code: str) -> tuple[str, list[str]]:
    """Return (receptor PDB text [ATOM only], ligand HETATM lines for the first
    instance of ``ligand_code``)."""
    receptor_lines: list[str] = []
    ligand_lines: list[str] = []
    seen_chain_resseq: str | None = None
    for line in pdb_path.read_text().splitlines():
        rec = line[:6].strip()
        if rec == "ATOM":
            receptor_lines.append(line)
        elif rec == "HETATM" and line[17:20].strip() == ligand_code.upper():
            key = line[20:27]  # chain + resSeq: keep only the first instance
            if seen_chain_resseq is None:
                seen_chain_resseq = key
            if key == seen_chain_resseq:
                ligand_lines.append(line)
    receptor_lines.append("END")
    return "\n".join(receptor_lines) + "\n", ligand_lines


def reference_ligand_mol(ligand_lines: list[str], smiles: str) -> Chem.Mol:
    """RDKit mol of the crystal ligand with correct bond orders (template)."""
    block = "\n".join(ligand_lines) + "\nEND\n"
    raw = Chem.MolFromPDBBlock(block, sanitize=False, proximityBonding=True)
    if raw is None:
        raise prep.PrepError("could not read crystal ligand coordinates")
    template = Chem.MolFromSmiles(smiles)
    if template is None:
        raise prep.PrepError(f"bad template SMILES {smiles!r}")
    try:
        mol = AllChem.AssignBondOrdersFromTemplate(template, raw)
    except Exception as exc:
        raise prep.PrepError(f"bond-order assignment failed: {exc}")
    return Chem.RemoveHs(mol)


# --------------------------------------------------------------------------- #
# One redock
# --------------------------------------------------------------------------- #

def redock(
    pdb_id: str,
    engine: DockingEngine,
    *,
    ligand_code: str | None = None,
    params: DockParams | None = None,
    offline: bool = False,
    client=None,
) -> RedockResult:
    params = params or DockParams()
    workdir = _pdb_cache(pdb_id) / "work"
    workdir.mkdir(parents=True, exist_ok=True)
    try:
        pdb_path = fetch_pdb(pdb_id, offline=offline, client=client)
    except Exception as exc:
        return RedockResult(pdb_id, ligand_code, "error", detail=f"fetch failed: {exc}")

    # pick the crystal ligand (largest drug-like HETATM, skipping cofactors and
    # fragments) if not given explicitly
    if ligand_code is None:
        from ..targets.structure import ligand_instances
        ligs = [
            l for l in ligand_instances(pdb_path, fmt="pdb")
            if l.code.upper() not in _COFACTORS and l.n_atoms >= _MIN_DRUGLIKE_ATOMS
        ]
        if not ligs:
            return RedockResult(pdb_id, None, "no_druglike_ligand",
                                detail="no non-cofactor ligand with >= "
                                       f"{_MIN_DRUGLIKE_ATOMS} atoms")
        ligand_code = max(ligs, key=lambda l: l.n_atoms).code

    try:
        smi = ligand_smiles(ligand_code, offline=offline, client=client)
        ref = reference_ligand_mol(_split(pdb_path, ligand_code)[1], smi)
    except Exception as exc:
        return RedockResult(pdb_id, ligand_code, "prep_failed_ligand", detail=str(exc))

    receptor_text, _ = _split(pdb_path, ligand_code)
    rec_pdb = workdir / "receptor.pdb"
    rec_pdb.write_text(receptor_text)
    try:
        receptor = prep.prepare_receptor(rec_pdb, workdir)
    except Exception as exc:
        return RedockResult(pdb_id, ligand_code, "prep_failed_receptor", detail=str(exc))

    try:
        pdbqt, dock_mol = prep.ligand_pdbqt_from_smiles(smi, seed=params.seed)
        ligand = prep.write_ligand(pdbqt, dock_mol, workdir)
    except Exception as exc:
        return RedockResult(pdb_id, ligand_code, "prep_failed_ligand", detail=str(exc))

    conf = ref.GetConformer()
    coords = [tuple(conf.GetAtomPosition(i)) for i in range(ref.GetNumAtoms())]
    bb = bounding_box([(c[0], c[1], c[2]) for c in coords], padding=6.0)
    box = Box(center=tuple(bb["center"]), size=tuple(bb["size"]))

    res = engine.dock(receptor, ligand, box, params)
    if res.status != "ok" or not res.poses:
        return RedockResult(pdb_id, ligand_code, res.status if res.status != "ok" else "no_pose",
                            n_ligand_atoms=ref.GetNumAtoms(), detail=res.detail)

    top = res.poses[0]
    if not top.sdf:
        return RedockResult(pdb_id, ligand_code, "no_pose",
                            top_affinity=top.affinity_kcal_mol,
                            n_ligand_atoms=ref.GetNumAtoms(),
                            detail="top pose had no SDF to score RMSD")
    pose_mol = Chem.MolFromMolBlock(top.sdf, sanitize=False)
    if pose_mol is None:
        return RedockResult(pdb_id, ligand_code, "rmsd_atoms_mismatch",
                            top_affinity=top.affinity_kcal_mol,
                            n_ligand_atoms=ref.GetNumAtoms(),
                            detail="could not parse docked pose")
    pose_mol = Chem.RemoveHs(pose_mol)
    if pose_mol.GetNumAtoms() != ref.GetNumAtoms():
        return RedockResult(pdb_id, ligand_code, "rmsd_atoms_mismatch",
                            top_affinity=top.affinity_kcal_mol,
                            n_ligand_atoms=ref.GetNumAtoms(),
                            detail=f"pose has {pose_mol.GetNumAtoms()} atoms, ref {ref.GetNumAtoms()}")
    try:
        rmsd = float(Chem.rdMolAlign.GetBestRMS(pose_mol, ref))
    except Exception as exc:
        return RedockResult(pdb_id, ligand_code, "rmsd_atoms_mismatch",
                            top_affinity=top.affinity_kcal_mol,
                            n_ligand_atoms=ref.GetNumAtoms(),
                            detail=f"RMSD failed: {exc}")
    return RedockResult(pdb_id, ligand_code, "ok", rmsd=rmsd,
                        top_affinity=top.affinity_kcal_mol, n_ligand_atoms=ref.GetNumAtoms())


def run_benchmark(
    entries: list[dict[str, Any]],
    engine: DockingEngine,
    *,
    params: DockParams | None = None,
    offline: bool = False,
) -> dict[str, Any]:
    """Run every entry; return results + an honest summary (failures included)."""
    results = [
        redock(e["pdb_id"], engine, ligand_code=e.get("ligand_code"),
               params=params, offline=offline)
        for e in entries
    ]
    attempts = len(results)
    ok = [r for r in results if r.status == "ok"]
    successes = [r for r in ok if r.success]
    rmsds = sorted(r.rmsd for r in ok if r.rmsd is not None)
    summary = {
        "attempts": attempts,
        "docked_ok": len(ok),
        "success_le_2A": len(successes),
        "success_rate_over_all_attempts": round(len(successes) / attempts, 3) if attempts else None,
        "rmsd_min": rmsds[0] if rmsds else None,
        "rmsd_median": rmsds[len(rmsds) // 2] if rmsds else None,
        "rmsd_max": rmsds[-1] if rmsds else None,
        "failures": [asdict(r) for r in results if r.status != "ok"],
    }
    return {"results": [asdict(r) for r in results], "summary": summary,
            "engine": f"{engine.name} {engine.version}", "threshold_A": SUCCESS_RMSD}

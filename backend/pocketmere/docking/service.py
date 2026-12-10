"""Docking service: dock a ligand into a stored pocket and persist the run.

Ties the M3 target library (structure + pocket) to the M4 engine. A dock that
fails to prepare or produces no pose is stored as a failed run (status != 'ok',
zero poses) and returned as such — never a fabricated result. A missing engine
binary is an environment problem, surfaced distinctly so the UI can tell the
user to install it.
"""

from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path
from typing import Any

from .. import config, store
from ..targets.service import structure_file_path
from . import prep
from .engine import Box, DockParams, EngineBinaryMismatch, EngineBinaryMissing
from .vina import VinaEngine


class EngineUnavailable(RuntimeError):
    """The docking engine binary is not installed/verified on this machine."""


def _structure_as_pdb(structure_row: dict[str, Any], dest: Path) -> Path:
    """Materialise a receptor-only PDB (ATOM records) from a cached structure."""
    src = structure_file_path(structure_row)
    if not src.exists():
        raise prep.PrepError("structure file not in local cache; re-import online")
    import gemmi

    st = gemmi.read_structure(str(src))
    st.setup_entities()
    pdb_text = st.make_pdb_string()
    atom_lines = [ln for ln in pdb_text.splitlines() if ln.startswith("ATOM")]
    dest.write_text("\n".join(atom_lines) + "\nEND\n")
    return dest


def _resolve_ligand_smiles(conn, ligand_source: str, ligand_ref: str) -> str:
    if ligand_source == "smiles":
        return ligand_ref
    if ligand_source == "library":
        mol = store.get_molecule(conn, int(ligand_ref))
        if not mol:
            raise prep.PrepError(f"library molecule {ligand_ref} not found")
        return mol["canonical_smiles"]
    if ligand_source == "cocrystal":
        from .benchmark import ligand_smiles
        return ligand_smiles(ligand_ref)
    raise prep.PrepError(f"unknown ligand_source {ligand_source!r}")


def dock_into_pocket(
    conn: sqlite3.Connection,
    *,
    target_id: int,
    pocket_id: int,
    ligand_source: str,
    ligand_ref: str,
    params: DockParams | None = None,
    offline: bool = False,
) -> dict[str, Any]:
    params = params or DockParams()
    pocket = store.get_pocket(conn, pocket_id)
    if pocket is None or pocket["target_id"] != target_id:
        raise KeyError("pocket not found for this target")
    structure = store.get_structure(conn, pocket["structure_id"])
    if structure is None:
        raise KeyError("structure not found for this pocket")
    defn = pocket["definition"]
    if not defn.get("center") or not defn.get("size"):
        raise prep.PrepError("pocket has no box (center/size) to dock into")

    # Engine first: a missing binary is an environment problem, not a dock run.
    try:
        engine = VinaEngine.create(offline=offline)
    except (EngineBinaryMissing, EngineBinaryMismatch) as exc:
        raise EngineUnavailable(str(exc))

    workdir = config.docking_cache_dir() / f"t{target_id}" / f"p{pocket_id}"
    workdir.mkdir(parents=True, exist_ok=True)

    box = Box(center=tuple(defn["center"]), size=tuple(defn["size"]))
    common = dict(
        target_id=target_id, structure_id=structure["id"], pocket_id=pocket_id,
        ligand_source=ligand_source, ligand_ref=ligand_ref,
        engine_name=engine.name, engine_version=engine.version, engine_tier=engine.tier,
        box_center=box.center, box_size=box.size,
        exhaustiveness=params.exhaustiveness, num_modes=params.num_modes,
        energy_range=params.energy_range, seed=params.seed,
    )

    def _params_dump(extra: dict | None = None) -> dict:
        d = {"exhaustiveness": params.exhaustiveness, "num_modes": params.num_modes,
             "energy_range": params.energy_range, "seed": params.seed,
             "timeout_s": params.timeout_s}
        if extra:
            d.update(extra)
        return d

    # Prepare receptor + ligand; a prep failure is a recorded failed run.
    try:
        smi = _resolve_ligand_smiles(conn, ligand_source, ligand_ref)
        rec_pdb = _structure_as_pdb(structure, workdir / "receptor_in.pdb")
        receptor = prep.prepare_receptor(rec_pdb, workdir)
        pdbqt, mol = prep.ligand_pdbqt_from_smiles(smi, seed=params.seed)
        ligand = prep.write_ligand(pdbqt, mol, workdir)
    except prep.PrepError as exc:
        run_id = store.create_docking_run(
            conn, **common, params=_params_dump(), status="prep_failed", status_detail=str(exc))
        return load_docking_run(conn, run_id)

    res = engine.dock(receptor, ligand, box, params)
    run_id = store.create_docking_run(
        conn, **common,
        params=_params_dump({"receptor_sha256": receptor.sha256,
                             "ligand_sha256": ligand.sha256,
                             "receptor_notes": receptor.notes}),
        status=res.status, status_detail=res.detail,
    )
    if res.status == "ok":
        run_dir = workdir / f"run_{run_id}"
        run_dir.mkdir(parents=True, exist_ok=True)
        for pose in res.poses:
            sdf_path = None
            sha = None
            if pose.sdf:
                p = run_dir / f"pose_{pose.mode_rank}.sdf"
                p.write_text(pose.sdf)
                sdf_path = str(p.relative_to(config.data_dir()))
                sha = hashlib.sha256(pose.sdf.encode()).hexdigest()
            store.add_docking_pose(
                conn, run_id, mode_rank=pose.mode_rank,
                affinity_kcal_mol=pose.affinity_kcal_mol,
                rmsd_lb=pose.rmsd_lb, rmsd_ub=pose.rmsd_ub,
                pose_sdf_path=sdf_path, sha256=sha,
            )
    return load_docking_run(conn, run_id)


def load_docking_run(conn: sqlite3.Connection, run_id: int) -> dict[str, Any]:
    run = store.get_docking_run(conn, run_id)
    if run is None:
        raise KeyError("docking run not found")
    run["poses"] = store.poses_for_run(conn, run_id)
    return run


def pose_sdf_path(pose_row: dict[str, Any]) -> Path:
    return config.data_dir() / pose_row["pose_sdf_path"]

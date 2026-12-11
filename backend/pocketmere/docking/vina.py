"""VinaEngine: AutoDock Vina via subprocess, behind the DockingEngine interface.

The engine binary is the pinned Vina executable (DR-0010), located/verified by
``engine.ensure_vina_binary``. Poses are parsed from the output PDBQT's
``REMARK VINA RESULT`` lines (affinity + Vina's own RMSD bounds) and converted
back to per-pose SDF with Meeko, so they can be stored and shown in Mol*.
"""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from .engine import (
    Box,
    DockingEngine,
    DockParams,
    DockResult,
    LigandInput,
    Pose,
    ReceptorInput,
    ensure_vina_binary,
)


def parse_vina_remarks(pdbqt_text: str) -> list[tuple[float, float, float]]:
    """Return [(affinity_kcal_mol, rmsd_lb, rmsd_ub), ...] in pose order."""
    out: list[tuple[float, float, float]] = []
    for line in pdbqt_text.splitlines():
        if line.startswith("REMARK VINA RESULT:"):
            parts = line.split(":", 1)[1].split()
            if len(parts) >= 3:
                out.append((float(parts[0]), float(parts[1]), float(parts[2])))
    return out


def _poses_to_sdf_blocks(out_pdbqt: Path) -> list[str]:
    """Per-pose SDF blocks (Meeko rebuilds bond orders from the stored SMILES)."""
    from meeko import PDBQTMolecule, RDKitMolCreate

    pmol = PDBQTMolecule.from_file(str(out_pdbqt), skip_typing=True)
    res = RDKitMolCreate.write_sd_string(pmol)
    sdf = res[0] if isinstance(res, tuple) else res
    return [b.strip() + "\n$$$$\n" for b in sdf.split("$$$$") if b.strip()]


class VinaEngine:
    """Tier-L docking engine (implements the DockingEngine protocol)."""

    name = "vina"
    tier = "L"

    def __init__(self, binary_path: Path, version: str):
        self.binary_path = Path(binary_path)
        self.version = version

    @classmethod
    def create(cls, *, offline: bool = False, fetch=None) -> "VinaEngine":
        path, version = ensure_vina_binary(offline=offline, fetch=fetch)
        return cls(path, version)

    def dock(
        self, receptor: ReceptorInput, ligand: LigandInput, box: Box, params: DockParams
    ) -> DockResult:
        workdir = Path(tempfile.mkdtemp(prefix="vina_", dir=ligand.pdbqt_path.parent))
        out_pdbqt = workdir / "out.pdbqt"
        cmd = [
            str(self.binary_path),
            "--receptor", str(receptor.pdbqt_path),
            "--ligand", str(ligand.pdbqt_path),
            "--center_x", f"{box.center[0]:.3f}",
            "--center_y", f"{box.center[1]:.3f}",
            "--center_z", f"{box.center[2]:.3f}",
            "--size_x", f"{box.size[0]:.3f}",
            "--size_y", f"{box.size[1]:.3f}",
            "--size_z", f"{box.size[2]:.3f}",
            "--exhaustiveness", str(params.exhaustiveness),
            "--num_modes", str(params.num_modes),
            "--energy_range", str(params.energy_range),
            "--seed", str(params.seed),
            "--out", str(out_pdbqt),
        ]
        timeout = params.timeout_s if params.timeout_s and params.timeout_s > 0 else None
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return DockResult(status="timeout",
                              detail=f"Vina exceeded the {params.timeout_s}s budget")
        if proc.returncode != 0:
            return DockResult(status="error",
                              detail=(proc.stderr or proc.stdout).strip()[:400],
                              raw_log=proc.stdout)
        if not out_pdbqt.exists():
            return DockResult(status="no_pose",
                              detail="Vina produced no output poses", raw_log=proc.stdout)

        remarks = parse_vina_remarks(out_pdbqt.read_text())
        if not remarks:
            return DockResult(status="no_pose",
                              detail="No VINA RESULT records in the output", raw_log=proc.stdout)
        try:
            sdf_blocks = _poses_to_sdf_blocks(out_pdbqt)
        except Exception as exc:  # pose rebuild is best-effort; scores still stand
            sdf_blocks = []
            note = f"pose SDF rebuild failed: {exc}"
        else:
            note = None

        poses = []
        for i, (aff, lb, ub) in enumerate(remarks):
            poses.append(Pose(
                mode_rank=i + 1, affinity_kcal_mol=aff, rmsd_lb=lb, rmsd_ub=ub,
                sdf=sdf_blocks[i] if i < len(sdf_blocks) else None,
            ))
        return DockResult(status="ok", poses=poses, detail=note, raw_log=proc.stdout)


# Static type check: VinaEngine satisfies the DockingEngine protocol.
_: DockingEngine = VinaEngine(Path("/nonexistent"), "0")

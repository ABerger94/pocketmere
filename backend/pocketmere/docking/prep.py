"""Receptor and ligand preparation for docking (M4-2, DR-0010).

Ligand: RDKit (explicit Hs + ETKDG 3D embed + MMFF optimise) -> Meeko PDBQT.
Receptor: Meeko's ``mk_prepare_receptor`` (its own PDB reader, no prody) ->
rigid receptor PDBQT with gasteiger charges and template hydrogens.

Honesty note (A-8): hydrogens are added for the ligand's formal-charge state as
given (RDKit ``AddHs``); this is NOT pKa-based protonation at a target pH. The
redocking benchmark (M4-3) measures whether this prep actually reproduces known
poses, so the assumption is tested rather than trusted.
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

from rdkit import Chem
from rdkit.Chem import AllChem

from .engine import LigandInput, ReceptorInput


class PrepError(RuntimeError):
    """Receptor or ligand preparation failed (recorded as a run failure, §8)."""


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


# --------------------------------------------------------------------------- #
# Ligand
# --------------------------------------------------------------------------- #

def ligand_pdbqt_from_smiles(smiles: str, *, seed: int = 42) -> tuple[str, Chem.Mol]:
    """Return (PDBQT string, embedded RDKit mol) for a SMILES. Raises PrepError."""
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise PrepError(f"RDKit could not parse the ligand SMILES: {smiles!r}")
    return _ligand_pdbqt_from_mol(mol, seed=seed)


def _ligand_pdbqt_from_mol(mol: Chem.Mol, *, seed: int = 42) -> tuple[str, Chem.Mol]:
    from meeko import MoleculePreparation, PDBQTWriterLegacy

    mol = Chem.AddHs(mol)
    params = AllChem.ETKDGv3()
    params.randomSeed = seed
    if AllChem.EmbedMolecule(mol, params) != 0:
        raise PrepError("RDKit ETKDG could not embed a 3D conformer for the ligand")
    try:
        AllChem.MMFFOptimizeMolecule(mol)
    except Exception:
        pass  # optimisation is best-effort; the embedded geometry is still valid
    setups = MoleculePreparation().prepare(mol)
    if not setups:
        raise PrepError("Meeko produced no molecule setup for the ligand")
    pdbqt, ok, msg = PDBQTWriterLegacy.write_string(setups[0])
    if not ok:
        raise PrepError(f"Meeko could not write the ligand PDBQT: {msg}")
    return pdbqt, mol


def write_ligand(pdbqt: str, mol: Chem.Mol, dest_dir: Path, stem: str = "ligand") -> LigandInput:
    dest_dir.mkdir(parents=True, exist_ok=True)
    path = dest_dir / f"{stem}.pdbqt"
    path.write_text(pdbqt)
    return LigandInput(pdbqt_path=path, sha256=_sha256_bytes(pdbqt.encode()), rdkit_mol=mol)


# --------------------------------------------------------------------------- #
# Receptor
# --------------------------------------------------------------------------- #

def prepare_receptor(pdb_path: Path, dest_dir: Path, stem: str = "receptor") -> ReceptorInput:
    """Prepare a rigid receptor PDBQT from a *PDB* file via Meeko.

    Input must be PDB (not mmCIF) — the caller converts mmCIF with gemmi first.
    Uses ``--read_pdb`` (Meeko's own reader) so no prody is required.
    """
    pdb_path = Path(pdb_path)
    if not pdb_path.exists():
        raise PrepError(f"Receptor PDB not found: {pdb_path}")
    dest_dir.mkdir(parents=True, exist_ok=True)
    out_base = dest_dir / stem
    cmd = [
        sys.executable, "-m", "meeko.cli.mk_prepare_receptor",
        "--read_pdb", str(pdb_path),
        "-o", str(out_base),
        "-p",                       # write the PDBQT
        "--charge_model", "gasteiger",
        "--allow_bad_res",          # drop residues that don't match templates
                                    # (incomplete crystal side chains) instead of
                                    # failing the whole receptor — recorded below
        "--default_altloc", "A",    # pick a single altloc where the crystal has
                                    # alternate conformations
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    out_pdbqt = out_base.with_suffix(".pdbqt")
    if proc.returncode != 0 or not out_pdbqt.exists():
        raise PrepError(
            "mk_prepare_receptor failed "
            f"(exit {proc.returncode}): {(proc.stderr or proc.stdout).strip()[:400]}"
        )
    notes = _deleted_residues_note(proc.stdout + "\n" + proc.stderr)
    return ReceptorInput(pdbqt_path=out_pdbqt, sha256=_sha256_file(out_pdbqt), notes=notes)


def _deleted_residues_note(log: str) -> str | None:
    """Record residues Meeko dropped (incomplete side chains), for provenance."""
    dropped = [
        ln.strip() for ln in log.splitlines()
        if "template matching failed" in ln.lower() or "ignored due to allow_bad_res" in ln.lower()
    ]
    return "; ".join(dropped)[:500] if dropped else None

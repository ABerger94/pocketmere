"""Tier L analog enumerator (M6, DR-0013 decision 1).

Deterministic single-site edits around a seed molecule using RDKit
editable-mol operations from a fixed, named transformation library.
This is matched-molecular-pair-style analog enumeration — a classical
technique for exploring around a known ligand. It is NOT de novo AI
generation and is never labelled as such.

Rules (DR-0013 decision 2): seeded selection, count + wall-clock
budgets enforced during enumeration, RDKit sanitization + stated
filters, InChIKey dedupe, Morgan Tanimoto similarity to seed reported
descriptively.
"""

from __future__ import annotations

import random
import time
from typing import Any, Callable

from rdkit import Chem, RDLogger
from rdkit.Chem import AllChem, Descriptors

from ..chem import RDKIT_VERSION
from .base import (
    MAX_SEED_SMILES_CHARS,
    GeneratedCandidate,
    GenerationParams,
    GenerationResult,
    InvalidSeed,
)

RDLogger.DisableLog("rdApp.*")

GENERATOR_NAME = "analog-enumerator"
GENERATOR_VERSION = "1.0.0"
METHOD_LABEL = (
    "enumerated analogs (single-site matched-molecular-pair-style edits, "
    "RDKit; not de novo AI generation)"
)

# Stated filters (DR-0013 decision 2).
MIN_HEAVY_ATOMS, MAX_HEAVY_ATOMS = 5, 80
MIN_MW, MAX_MW = 80.0, 800.0


def _sanitize(mol: Any) -> Any | None:
    try:
        Chem.SanitizeMol(mol)
        return mol
    except Exception:
        return None


def _edit_atom(mol: Any, idx: int, atomic_num: int) -> Any | None:
    """Copy mol, change one atom's element, clear its chirality."""
    em = Chem.RWMol(Chem.Mol(mol))
    atom = em.GetAtomWithIdx(idx)
    atom.SetAtomicNum(atomic_num)
    atom.SetChiralTag(Chem.ChiralType.CHI_UNSPECIFIED)
    atom.SetIsAromatic(False)
    atom.SetNumExplicitHs(0)
    return _sanitize(em.GetMol())


def _add_substituent(mol: Any, idx: int, atomic_num: int) -> Any | None:
    """Copy mol, attach a new terminal atom to atom idx."""
    em = Chem.RWMol(Chem.Mol(mol))
    new_idx = em.AddAtom(Chem.Atom(atomic_num))
    em.AddBond(idx, new_idx, Chem.BondType.SINGLE)
    return _sanitize(em.GetMol())


def _delete_terminal(mol: Any, idx: int) -> Any | None:
    em = Chem.RWMol(Chem.Mol(mol))
    em.RemoveAtom(idx)
    return _sanitize(em.GetMol())


# Each transformation: (name, site predicate, edit fn). Sites are atom
# indices in the seed; the edit is applied to a fresh copy each time.
def _is_methyl(atom: Any) -> bool:
    # Methyl on carbon only: editing N/O-methyls makes unstable graphs
    # (hemiaminals etc.) that sanitize but are not defensible analogs.
    if atom.GetAtomicNum() != 6 or atom.GetDegree() != 1 or atom.GetIsAromatic():
        return False
    nbr = list(atom.GetNeighbors())[0]
    return nbr.GetAtomicNum() == 6


def _is_aromatic_ch(atom: Any) -> bool:
    return atom.GetIsAromatic() and atom.GetAtomicNum() == 6 and atom.GetTotalNumHs() >= 1


def _is_phenol_o(atom: Any, mol: Any) -> bool:
    if atom.GetAtomicNum() != 8 or atom.GetDegree() != 1:
        return False
    nbr = list(atom.GetNeighbors())[0]
    return nbr.GetIsAromatic()


def _is_hydroxyl_o(atom: Any) -> bool:
    return atom.GetAtomicNum() == 8 and atom.GetDegree() == 1


def _is_ring_ch2(atom: Any) -> bool:
    return (atom.GetAtomicNum() == 6 and atom.IsInRing()
            and not atom.GetIsAromatic() and atom.GetTotalNumHs() == 2)


def _is_amide_nh(atom: Any, mol: Any) -> bool:
    if atom.GetAtomicNum() != 7 or atom.GetIsAromatic():
        return False
    for nbr in atom.GetNeighbors():
        if nbr.GetAtomicNum() == 6:
            for nn in nbr.GetNeighbors():
                bond = mol.GetBondBetweenAtoms(nbr.GetIdx(), nn.GetIdx())
                if nn.GetAtomicNum() == 8 and bond.GetBondType() == Chem.BondType.DOUBLE:
                    return True
    return False


def _is_methoxy_c(atom: Any, mol: Any) -> bool:
    if atom.GetAtomicNum() != 6 or atom.GetDegree() != 1 or atom.GetIsAromatic():
        return False
    nbr = list(atom.GetNeighbors())[0]
    return nbr.GetAtomicNum() == 8


def _is_halogen(atom: Any) -> bool:
    return atom.GetAtomicNum() in (9, 17, 35) and atom.GetDegree() == 1


# (transformation name, predicate(atom, mol)->bool, edit(mol, idx)->mol|None)
_TRANSFORMATIONS: list[tuple[str, Callable[[Any, Any], bool], Callable[[Any, int], Any]]] = [
    ("methyl->fluorine", lambda a, m: _is_methyl(a) and not _is_methoxy_c(a, m),
     lambda m, i: _edit_atom(m, i, 9)),
    ("methyl->chlorine", lambda a, m: _is_methyl(a) and not _is_methoxy_c(a, m),
     lambda m, i: _edit_atom(m, i, 17)),
    ("methyl->hydroxyl", lambda a, m: _is_methyl(a) and not _is_methoxy_c(a, m),
     lambda m, i: _edit_atom(m, i, 8)),
    ("methyl->ethyl (homologation)", lambda a, m: _is_methyl(a) and not _is_methoxy_c(a, m),
     lambda m, i: _add_substituent(m, i, 6)),
    ("methyl deletion", lambda a, m: _is_methyl(a) and not _is_methoxy_c(a, m),
     lambda m, i: _delete_terminal(m, i)),
    ("methoxy->hydroxyl (demethylation)", lambda a, m: _is_methoxy_c(a, m),
     lambda m, i: _delete_terminal(m, i)),
    ("aromatic CH->C-F", lambda a, m: _is_aromatic_ch(a),
     lambda m, i: _add_substituent(m, i, 9)),
    ("aromatic CH->C-Cl", lambda a, m: _is_aromatic_ch(a),
     lambda m, i: _add_substituent(m, i, 17)),
    ("aromatic CH->C-CH3", lambda a, m: _is_aromatic_ch(a),
     lambda m, i: _add_substituent(m, i, 6)),
    ("aromatic CH->C-OH", lambda a, m: _is_aromatic_ch(a),
     lambda m, i: _add_substituent(m, i, 8)),
    ("aromatic CH->N (aza)", lambda a, m: _is_aromatic_ch(a),
     lambda m, i: _aza(m, i)),
    ("phenol OH->OCH3", lambda a, m: _is_phenol_o(a, m),
     lambda m, i: _add_substituent(m, i, 6)),
    ("hydroxyl->fluorine", lambda a, m: _is_hydroxyl_o(a),
     lambda m, i: _edit_atom(m, i, 9)),
    ("ring CH2->O", lambda a, m: _is_ring_ch2(a),
     lambda m, i: _edit_atom(m, i, 8)),
    ("ring CH2->NH", lambda a, m: _is_ring_ch2(a),
     lambda m, i: _edit_atom(m, i, 7)),
    ("amide NH->O (ester)", lambda a, m: _is_amide_nh(a, m),
     lambda m, i: _edit_atom(m, i, 8)),
    ("halogen->methyl", lambda a, m: _is_halogen(a),
     lambda m, i: _edit_atom(m, i, 6)),
    ("halogen deletion", lambda a, m: _is_halogen(a),
     lambda m, i: _delete_terminal(m, i)),
]


def _aza(mol: Any, idx: int) -> Any | None:
    em = Chem.RWMol(Chem.Mol(mol))
    atom = em.GetAtomWithIdx(idx)
    atom.SetAtomicNum(7)
    # aromatic carbon -> aromatic nitrogen keeps aromaticity
    return _sanitize(em.GetMol())


def _validate(mol: Any) -> tuple[str, str] | tuple[None, str]:
    """Return (canonical_smiles, inchikey) or (None, rejection_reason)."""
    if len(Chem.GetMolFrags(mol)) != 1:
        return None, "multi_fragment"
    if any(a.GetNumRadicalElectrons() > 0 for a in mol.GetAtoms()):
        return None, "radical"
    heavy = mol.GetNumHeavyAtoms()
    if not (MIN_HEAVY_ATOMS <= heavy <= MAX_HEAVY_ATOMS):
        return None, "heavy_atom_count"
    mw = Descriptors.MolWt(mol)
    if not (MIN_MW <= mw <= MAX_MW):
        return None, "molecular_weight"
    try:
        smiles = Chem.MolToSmiles(mol)
    except Exception:
        return None, "canonicalization"
    if Chem.MolFromSmiles(smiles) is None:
        return None, "reparse"
    try:
        inchikey = Chem.MolToInchiKey(mol) or smiles
    except Exception:
        inchikey = smiles
    return (smiles, inchikey), ""  # type: ignore[return-value]


class AnalogEnumerator:
    name = GENERATOR_NAME
    version = GENERATOR_VERSION
    tier = "L"
    method_label = METHOD_LABEL

    def availability(self) -> dict[str, Any]:
        return {
            "available": True,
            "reason": None,
            "name": self.name,
            "version": self.version,
            "tier": self.tier,
            "method": self.method_label,
            "rdkit_version": RDKIT_VERSION,
        }

    def generate(self, seed_smiles: str, params: GenerationParams) -> GenerationResult:
        params = params.clamped()
        start = time.monotonic()
        if not seed_smiles or len(seed_smiles) > MAX_SEED_SMILES_CHARS:
            raise InvalidSeed(
                f"Seed SMILES missing or longer than {MAX_SEED_SMILES_CHARS} characters."
            )
        seed_mol = Chem.MolFromSmiles(seed_smiles)
        if seed_mol is None:
            raise InvalidSeed(f"Could not parse seed SMILES: {seed_smiles!r}")
        if len(Chem.GetMolFrags(seed_mol)) != 1:
            raise InvalidSeed("Seed must be a single fragment.")
        parent_smiles = Chem.MolToSmiles(seed_mol)
        try:
            seed_key = Chem.MolToInchiKey(seed_mol) or parent_smiles
        except Exception:
            seed_key = parent_smiles
        seed_fp = AllChem.GetMorganFingerprintAsBitVect(seed_mol, 2, nBits=2048)

        rejected: dict[str, int] = {}
        pool: list[GeneratedCandidate] = []
        seen_keys: set[str] = {seed_key}
        budget_hit = False

        # Deterministic enumeration order: transformation library order,
        # then atom index. Selection shuffles with the run seed.
        for tname, predicate, edit in _TRANSFORMATIONS:
            for atom in seed_mol.GetAtoms():
                if time.monotonic() - start > params.time_budget_s:
                    budget_hit = True
                    break
                if not predicate(atom, seed_mol):
                    continue
                product = edit(seed_mol, atom.GetIdx())
                if product is None:
                    rejected["sanitization"] = rejected.get("sanitization", 0) + 1
                    continue
                validated, reason = _validate(product)
                if validated is None:
                    rejected[reason] = rejected.get(reason, 0) + 1
                    continue
                smiles, key = validated  # type: ignore[misc]
                if key in seen_keys:
                    rejected["duplicate_or_seed"] = rejected.get("duplicate_or_seed", 0) + 1
                    continue
                seen_keys.add(key)
                fp = AllChem.GetMorganFingerprintAsBitVect(product, 2, nBits=2048)
                from rdkit import DataStructs
                sim = float(DataStructs.TanimotoSimilarity(seed_fp, fp))
                pool.append(GeneratedCandidate(
                    smiles=smiles,
                    transformation=f"{tname} at atom {atom.GetIdx()}",
                    parent_smiles=parent_smiles,
                    similarity_to_seed=round(sim, 4),
                ))
            if budget_hit:
                break

        # Seeded selection, round-robin across transformation kinds so a
        # small count still spans edit types (diversity, stated in DR-0013).
        rng = random.Random(params.seed)
        by_kind: dict[str, list[GeneratedCandidate]] = {}
        for cand in pool:
            kind = cand.transformation.rsplit(" at atom ", 1)[0]
            by_kind.setdefault(kind, []).append(cand)
        for group in by_kind.values():
            rng.shuffle(group)
        kinds = sorted(by_kind)
        rng.shuffle(kinds)
        selected: list[GeneratedCandidate] = []
        while len(selected) < params.count and any(by_kind[k] for k in kinds):
            for kind in kinds:
                if by_kind[kind] and len(selected) < params.count:
                    selected.append(by_kind[kind].pop())

        elapsed = time.monotonic() - start
        if not selected:
            return GenerationResult(
                status="empty",
                detail=(
                    "No valid analogs enumerated from this seed with the "
                    "transformation library and stated filters."
                ),
                rejected=rejected, elapsed_s=round(elapsed, 3), pool_size=len(pool),
            )
        return GenerationResult(
            status="partial_budget" if budget_hit else "ok",
            candidates=selected,
            detail=(
                f"Time budget {params.time_budget_s}s reached during enumeration; "
                "returning the valid candidates found so far."
                if budget_hit else None
            ),
            rejected=rejected, elapsed_s=round(elapsed, 3), pool_size=len(pool),
        )

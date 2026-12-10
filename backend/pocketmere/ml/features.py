"""Molecular featurization for the baseline backend: Morgan (ECFP) fingerprints.

Uses RDKit's current `rdFingerprintGenerator` API (the legacy
`GetMorganFingerprintAsBitVect` is deprecated in RDKit 2026.x).
"""

from __future__ import annotations

import numpy as np
from rdkit import Chem, DataStructs
from rdkit.Chem import rdFingerprintGenerator

_RADIUS = 2
_NBITS = 2048
_GEN = rdFingerprintGenerator.GetMorganGenerator(radius=_RADIUS, fpSize=_NBITS)

FP_RADIUS = _RADIUS
FP_NBITS = _NBITS


def fingerprint(smiles: str):
    """Return (ExplicitBitVect, np.ndarray[uint8]) or raise ValueError on bad SMILES."""
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise ValueError(f"Could not parse SMILES for featurization: {smiles!r}")
    bv = _GEN.GetFingerprint(mol)
    arr = np.zeros((_NBITS,), dtype=np.uint8)
    DataStructs.ConvertToNumpyArray(bv, arr)
    return bv, arr


def featurize_many(smiles_list: list[str]):
    """Return (X: np.ndarray[n, nbits], bitvects: list, kept_index: list[int]).

    SMILES that fail to parse are skipped and their indices omitted from kept_index.
    """
    rows = []
    bvs = []
    kept = []
    for i, smi in enumerate(smiles_list):
        try:
            bv, arr = fingerprint(smi)
        except ValueError:
            continue
        rows.append(arr)
        bvs.append(bv)
        kept.append(i)
    X = np.vstack(rows) if rows else np.zeros((0, _NBITS), dtype=np.uint8)
    return X, bvs, kept


def max_tanimoto(query_bv, train_bvs: list) -> float:
    """Max Tanimoto similarity of a query fingerprint to the training set."""
    if not train_bvs:
        return 0.0
    sims = DataStructs.BulkTanimotoSimilarity(query_bv, train_bvs)
    return float(max(sims)) if sims else 0.0

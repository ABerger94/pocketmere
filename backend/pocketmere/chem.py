"""RDKit cheminformatics service (Tier L, local CPU).

Parse a molecule (SMILES / built-in name / MOL block), compute descriptors with
full labelling, render 2D (SVG), and embed a 3D conformer (MOL block) for the
viewer. Every descriptor carries its model (RDKit + version), unit, and an
explicit uncertainty kind — "no unlabeled numbers anywhere" (design doc §5.2).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import rdkit
from rdkit import Chem
from rdkit.Chem import AllChem, Crippen, Descriptors, Draw, Lipinski, rdMolDescriptors
from rdkit.Chem import rdDepictor

from .seeds import resolve_name

RDKIT_VERSION = rdkit.__version__

# ETKDG embedding is stochastic; we pin a seed so a molecule's 3D conformer is
# reproducible on this machine (design doc §5 reproducibility).
DEFAULT_EMBED_SEED = 0xC0FFEE


class MoleculeParseError(ValueError):
    """Raised when an input cannot be turned into a molecule (fail loudly, never guess)."""


@dataclass
class ParsedMolecule:
    mol: Any  # rdkit.Chem.Mol
    display_name: str | None
    canonical_smiles: str
    inchikey: str | None
    formula: str


def parse(kind: str, value: str, name: str | None = None) -> ParsedMolecule:
    """Turn a raw import into an RDKit molecule.

    kind: "smiles" | "name" | "molblock".
    """
    kind = kind.lower().strip()
    display_name = name

    if kind == "smiles":
        mol = Chem.MolFromSmiles(value)
        if mol is None:
            raise MoleculeParseError(f"Could not parse SMILES: {value!r}")
    elif kind == "molblock":
        mol = Chem.MolFromMolBlock(value)
        if mol is None:
            raise MoleculeParseError("Could not parse MOL block.")
    elif kind == "name":
        seed = resolve_name(value)
        if seed is None:
            raise MoleculeParseError(
                f"Offline name resolution does not know {value!r}. "
                "M1 resolves only a small built-in seed table; live name lookup "
                "(PubChem) arrives in M3. Import by SMILES or MOL block instead."
            )
        mol = Chem.MolFromSmiles(seed.smiles)
        if mol is None:  # pragma: no cover - seeds are validated
            raise MoleculeParseError(f"Seed SMILES for {value!r} failed to parse.")
        display_name = display_name or seed.name
    else:
        raise MoleculeParseError(f"Unknown import kind: {kind!r} (expected smiles|name|molblock).")

    try:
        canonical = Chem.MolToSmiles(mol)
    except Exception as exc:  # pragma: no cover
        raise MoleculeParseError(f"Canonicalization failed: {exc}") from exc

    try:
        inchikey = Chem.MolToInchiKey(mol) or None
    except Exception:
        inchikey = None

    formula = rdMolDescriptors.CalcMolFormula(mol)

    return ParsedMolecule(
        mol=mol,
        display_name=display_name,
        canonical_smiles=canonical,
        inchikey=inchikey,
        formula=formula,
    )


def _item(endpoint: str, value: float | int, unit: str, *, method: str) -> dict[str, Any]:
    """A fully-labelled descriptor record.

    Descriptors are exact deterministic functions of the 2D structure, so
    uncertainty is None with kind "deterministic". ADMET *predictions* in M2
    reuse this same shape but carry real uncertainty.
    """
    return {
        "endpoint": endpoint,
        "value": value,
        "unit": unit,
        "model_name": "RDKit",
        "model_version": RDKIT_VERSION,
        "method": method,
        "uncertainty": None,
        "uncertainty_kind": "deterministic",
    }


def descriptors(mol: Any) -> list[dict[str, Any]]:
    """Compute the M1 descriptor panel, each value fully labelled."""
    return [
        _item("molecular_weight", round(Descriptors.MolWt(mol), 4), "g/mol", method="Descriptors.MolWt"),
        _item("logp", round(Crippen.MolLogP(mol), 4), "log10 (unitless)", method="Crippen.MolLogP (Wildman-Crippen)"),
        _item("tpsa", round(rdMolDescriptors.CalcTPSA(mol), 4), "Å²", method="rdMolDescriptors.CalcTPSA (Ertl)"),
        _item("rotatable_bonds", rdMolDescriptors.CalcNumRotatableBonds(mol), "count", method="CalcNumRotatableBonds"),
        _item("h_bond_donors", Lipinski.NumHDonors(mol), "count", method="Lipinski.NumHDonors"),
        _item("h_bond_acceptors", Lipinski.NumHAcceptors(mol), "count", method="Lipinski.NumHAcceptors"),
        _item("heavy_atoms", mol.GetNumHeavyAtoms(), "count", method="Mol.GetNumHeavyAtoms"),
        _item("aromatic_rings", rdMolDescriptors.CalcNumAromaticRings(mol), "count", method="CalcNumAromaticRings"),
        _item("fraction_csp3", round(rdMolDescriptors.CalcFractionCSP3(mol), 4), "fraction", method="CalcFractionCSP3"),
    ]


def _value_of(items: list[dict[str, Any]], endpoint: str) -> float:
    for it in items:
        if it["endpoint"] == endpoint:
            return float(it["value"])
    raise KeyError(endpoint)  # pragma: no cover


def drug_likeness_flags(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Lipinski Rule-of-5 and Veber flags, computed from the labelled descriptors.

    Reported as individual boolean checks plus a violation count — not a single
    pass/fail verdict presented alone (design doc §3.4 ranking honesty, applied
    to flags too).
    """
    mw = _value_of(items, "molecular_weight")
    logp = _value_of(items, "logp")
    hbd = _value_of(items, "h_bond_donors")
    hba = _value_of(items, "h_bond_acceptors")
    rotb = _value_of(items, "rotatable_bonds")
    tpsa = _value_of(items, "tpsa")

    lipinski_checks = {
        "mw_le_500": mw <= 500,
        "logp_le_5": logp <= 5,
        "hbd_le_5": hbd <= 5,
        "hba_le_10": hba <= 10,
    }
    violations = sum(1 for ok in lipinski_checks.values() if not ok)

    veber_checks = {
        "rotatable_bonds_le_10": rotb <= 10,
        "tpsa_le_140": tpsa <= 140,
    }

    return {
        "lipinski": {
            **lipinski_checks,
            "violations": violations,
            # Classic Ro5 tolerates at most one violation.
            "passes": violations <= 1,
            "rule": "Lipinski Ro5: MW<=500, logP<=5, HBD<=5, HBA<=10 (<=1 violation)",
        },
        "veber": {
            **veber_checks,
            "passes": all(veber_checks.values()),
            "rule": "Veber: rotatable bonds<=10 and TPSA<=140 Å²",
        },
    }


def to_svg(mol: Any, width: int = 320, height: int = 240) -> str:
    """2D depiction as SVG (RDKit MolDraw2DSVG)."""
    m = Chem.Mol(mol)
    rdDepictor.Compute2DCoords(m)
    drawer = Draw.rdMolDraw2D.MolDraw2DSVG(width, height)
    opts = drawer.drawOptions()
    opts.clearBackground = False
    drawer.DrawMolecule(m)
    drawer.FinishDrawing()
    return drawer.GetDrawingText()


@dataclass
class Embedded3D:
    molblock: str
    params: dict[str, Any] = field(default_factory=dict)


def to_mol3d(mol: Any, seed: int = DEFAULT_EMBED_SEED) -> Embedded3D:
    """Embed a single 3D conformer and return a V2000 MOL block for the viewer.

    ETKDGv3 + (best-effort) MMFF optimization. Coordinates are reproducible on
    this machine for a given seed, but NOT golden-tested for exact values
    (reproducible bit-for-bit here, to tolerance elsewhere — design doc §5).
    """
    mh = Chem.AddHs(mol)
    ps = AllChem.ETKDGv3()
    ps.randomSeed = seed
    cid = AllChem.EmbedMolecule(mh, ps)
    if cid < 0:
        # Fallback: retry with random coordinates allowed.
        ps.useRandomCoords = True
        cid = AllChem.EmbedMolecule(mh, ps)
    if cid < 0:
        raise MoleculeParseError("3D embedding failed for this molecule.")

    ff = "none"
    try:
        if AllChem.MMFFHasAllMoleculeParams(mh):
            AllChem.MMFFOptimizeMolecule(mh, confId=cid)
            ff = "MMFF94"
        else:
            AllChem.UFFOptimizeMolecule(mh, confId=cid)
            ff = "UFF"
    except Exception:
        ff = "none"

    molblock = Chem.MolToMolBlock(mh, confId=cid)
    return Embedded3D(
        molblock=molblock,
        params={
            "embed_method": "ETKDGv3",
            "seed": seed,
            "forcefield": ff,
            "explicit_hydrogens": True,
            "rdkit_version": RDKIT_VERSION,
        },
    )

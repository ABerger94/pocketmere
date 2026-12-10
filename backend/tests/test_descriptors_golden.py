"""Golden descriptor values — the heart of the M1 exit gate.

"Descriptors match RDKit reference values" (design doc §9). These values were
measured from RDKit 2026.09.3 on 2026-12-10 and frozen. They are deterministic
functions of the 2D structure, so they must reproduce bit-for-bit here and hold
to tolerance on the ASUS (design doc §5). If a dependency bump changes any of
them, DR-0003 must be reopened.
"""

from __future__ import annotations

import math

import pytest

from pocketmere import chem

# endpoint -> (expected value, absolute tolerance)
GOLDEN = {
    "aspirin": {
        "smiles": "CC(=O)Oc1ccccc1C(=O)O",
        "values": {
            "molecular_weight": (180.159, 0.01),
            "logp": (1.3101, 0.01),
            "tpsa": (63.60, 0.01),
            "rotatable_bonds": (2, 0),
            "h_bond_donors": (1, 0),
            "h_bond_acceptors": (3, 0),
            "aromatic_rings": (1, 0),
        },
        "lipinski_passes": True,
        "veber_passes": True,
    },
    "caffeine": {
        "smiles": "CN1C=NC2=C1C(=O)N(C(=O)N2C)C",
        "values": {
            "molecular_weight": (194.194, 0.01),
            "logp": (-1.0293, 0.01),
            "tpsa": (61.82, 0.01),
            "rotatable_bonds": (0, 0),
            "h_bond_donors": (0, 0),
            "h_bond_acceptors": (3, 0),
            "aromatic_rings": (2, 0),
        },
        "lipinski_passes": True,
        "veber_passes": True,
    },
}


@pytest.mark.parametrize("name", list(GOLDEN.keys()))
def test_descriptor_values_match_reference(name):
    spec = GOLDEN[name]
    parsed = chem.parse("smiles", spec["smiles"])
    items = {it["endpoint"]: it for it in chem.descriptors(parsed.mol)}

    for endpoint, (expected, tol) in spec["values"].items():
        assert endpoint in items, f"{endpoint} missing for {name}"
        got = items[endpoint]["value"]
        assert math.isclose(got, expected, abs_tol=tol), (
            f"{name}.{endpoint}: got {got}, expected {expected}±{tol}"
        )
        # Every number carries its label (design doc §5.2).
        assert items[endpoint]["model_name"] == "RDKit"
        assert items[endpoint]["model_version"]
        assert items[endpoint]["unit"]


@pytest.mark.parametrize("name", list(GOLDEN.keys()))
def test_drug_likeness_flags(name):
    spec = GOLDEN[name]
    parsed = chem.parse("smiles", spec["smiles"])
    items = chem.descriptors(parsed.mol)
    flags = chem.drug_likeness_flags(items)
    assert flags["lipinski"]["passes"] is spec["lipinski_passes"]
    assert flags["veber"]["passes"] is spec["veber_passes"]

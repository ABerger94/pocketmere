from __future__ import annotations

import pytest

from pocketmere import chem


def test_parse_smiles_identity():
    p = chem.parse("smiles", "CC(=O)Oc1ccccc1C(=O)O", name="aspirin")
    assert p.display_name == "aspirin"
    assert p.canonical_smiles  # canonicalized
    assert p.formula == "C9H8O4"
    # InChIKey present when RDKit has InChI support (standard wheel does).
    assert p.inchikey is None or len(p.inchikey) == 27


def test_parse_name_from_seed():
    p = chem.parse("name", "Caffeine")
    assert p.formula == "C8H10N4O2"
    assert p.display_name == "caffeine"


def test_parse_unknown_name_is_rejected_not_guessed():
    with pytest.raises(chem.MoleculeParseError) as ei:
        chem.parse("name", "totally-not-a-real-drug-xyz")
    assert "M3" in str(ei.value)  # points to the future live-lookup milestone


def test_parse_bad_smiles_fails_loudly():
    with pytest.raises(chem.MoleculeParseError):
        chem.parse("smiles", "this-is-not-smiles((((")


def test_molblock_roundtrip():
    p = chem.parse("smiles", "c1ccccc1")  # benzene
    mb = chem.to_mol3d(p.mol).molblock
    p2 = chem.parse("molblock", mb)
    assert p2.formula == "C6H6"


def test_svg_renders():
    p = chem.parse("smiles", "CC(=O)Oc1ccccc1C(=O)O")
    svg = chem.to_svg(p.mol)
    assert "<svg" in svg and "</svg>" in svg


def test_mol3d_has_3d_coords():
    p = chem.parse("smiles", "CC(=O)Oc1ccccc1C(=O)O")
    emb = chem.to_mol3d(p.mol)
    assert "V2000" in emb.molblock or "V3000" in emb.molblock
    assert emb.params["embed_method"] == "ETKDGv3"
    assert emb.params["explicit_hydrogens"] is True
    # A real 3D embed should not leave every z-coordinate at zero.
    # Atom lines in a V2000 block are "x y z Element ..." — the 4th field is the
    # element symbol, which distinguishes them from counts/bond lines.
    zs = []
    for line in emb.molblock.splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[3][:1].isalpha():
            try:
                zs.append(float(parts[2]))
            except ValueError:
                continue
    assert zs, "no atom coordinate lines found"
    assert any(abs(z) > 1e-6 for z in zs)

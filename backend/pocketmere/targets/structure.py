"""Structure parsing for pocket extraction (DR-0009).

Only job: read a cached mmCIF/PDB file and pull a co-crystal ligand's atom
coordinates so a binding-pocket bounding box can be computed. Structure
*rendering* is done client-side by Mol*; this module never renders.

Uses ``gemmi`` (mmCIF-native). Waters and common crystallization additives are
excluded from ligand candidates. The geometry (`bounding_box`) is pure and
unit-tested independent of any file.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Residue names that are heteroatoms but not interesting binding ligands:
# water + frequent buffer/cryo/ion species. Reported, never silently dropped
# from the raw file — only excluded from *ligand candidates*.
_NON_LIGAND = {
    "HOH", "DOD", "SO4", "PO4", "GOL", "EDO", "PEG", "ACT", "CL", "NA", "K",
    "MG", "CA", "ZN", "MN", "IOD", "BR", "FMT", "DMS", "TRS", "MES", "EPE",
    "OLC", "OLA", "PLM", "MYR",  # lipids/fatty acids common in membrane proteins
}

# Default padding (Å) added around a ligand's extent to form a docking box.
DEFAULT_PADDING = 4.0


@dataclass(frozen=True)
class LigandInstance:
    code: str          # PDB chemical-component id, e.g. 'NDX'
    chain: str
    seqid: str
    n_atoms: int
    coords: list[tuple[float, float, float]]


def bounding_box(
    coords: list[tuple[float, float, float]], padding: float = DEFAULT_PADDING
) -> dict[str, Any]:
    """Axis-aligned box around ``coords`` (+padding). Pure; no I/O.

    Returns center, size (padded extent), the raw min/max, and the padding used,
    so the box is fully reproducible and self-describing.
    """
    if not coords:
        raise ValueError("bounding_box needs at least one coordinate")
    xs = [c[0] for c in coords]
    ys = [c[1] for c in coords]
    zs = [c[2] for c in coords]
    lo = (min(xs), min(ys), min(zs))
    hi = (max(xs), max(ys), max(zs))
    center = [round((lo[i] + hi[i]) / 2.0, 3) for i in range(3)]
    size = [round(hi[i] - lo[i] + 2 * padding, 3) for i in range(3)]
    return {
        "center": center,
        "size": size,
        "min": [round(v, 3) for v in lo],
        "max": [round(v, 3) for v in hi],
        "padding": padding,
    }


def _read_structure(path_or_text: str | Path, fmt: str = "mmcif"):
    import gemmi

    if isinstance(path_or_text, Path) or (isinstance(path_or_text, str) and "\n" not in path_or_text):
        return gemmi.read_structure(str(path_or_text))
    # inline text (used by tests)
    if fmt == "pdb":
        return gemmi.read_pdb_string(path_or_text)
    return gemmi.make_structure_from_block(gemmi.cif.read_string(path_or_text).sole_block())


def ligand_instances(path_or_text: str | Path, fmt: str = "mmcif") -> list[LigandInstance]:
    """All non-water, non-additive hetero ligands in model 0, largest first."""
    st = _read_structure(path_or_text, fmt)
    if len(st) == 0:
        return []
    out: list[LigandInstance] = []
    for chain in st[0]:
        for res in chain:
            if res.het_flag != "H" or res.name in _NON_LIGAND:
                continue
            coords = [(a.pos.x, a.pos.y, a.pos.z) for a in res]
            if not coords:
                continue
            out.append(
                LigandInstance(
                    code=res.name, chain=chain.name, seqid=str(res.seqid),
                    n_atoms=len(coords), coords=coords,
                )
            )
    out.sort(key=lambda li: li.n_atoms, reverse=True)
    return out


def cocrystal_box(
    path_or_text: str | Path, fmt: str = "mmcif", code: str | None = None,
    padding: float = DEFAULT_PADDING,
) -> dict[str, Any] | None:
    """Box around a co-crystal ligand. If ``code`` is None, use the largest.

    Returns None when the structure has no qualifying ligand (e.g. an apo
    structure) — the caller then falls back to manual residue selection. Never
    invents a pocket.
    """
    ligs = ligand_instances(path_or_text, fmt)
    if not ligs:
        return None
    chosen = next((l for l in ligs if l.code == code), None) if code else ligs[0]
    if chosen is None:
        return None
    box = bounding_box(chosen.coords, padding=padding)
    box["derived_from"] = f"cocrystal:{chosen.code}"
    box["ligand_code"] = chosen.code
    box["ligand_n_atoms"] = chosen.n_atoms
    return box

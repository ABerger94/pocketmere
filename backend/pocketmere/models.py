"""Pydantic API schemas.

The response models make "every number is labelled" a structural guarantee:
a :class:`DescriptorItem` cannot be constructed without a model name, version,
and unit (design doc §5.2).
"""

from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class ImportRequest(BaseModel):
    kind: Literal["smiles", "name", "molblock"]
    value: str = Field(..., min_length=1)
    name: Optional[str] = None


class TargetImportRequest(BaseModel):
    chembl_target_id: Optional[str] = None
    query: Optional[str] = None
    pdb_id: Optional[str] = None
    max_ligands: int = Field(50, ge=1, le=500)


class PocketRequest(BaseModel):
    structure_id: int
    kind: Literal["ligand_box", "residue_set", "manual_box"]
    definition: dict[str, Any]
    derived_from: Optional[str] = None


class DockRequest(BaseModel):
    pocket_id: int
    ligand_source: Literal["smiles", "library", "cocrystal"]
    ligand_ref: str  # SMILES | molecule id | PDB ligand code
    exhaustiveness: int = Field(8, ge=1, le=32)
    num_modes: int = Field(9, ge=1, le=20)
    seed: int = 42
    timeout_s: int = Field(300, ge=0, le=1800)


class DescriptorItem(BaseModel):
    endpoint: str
    value: float
    unit: str
    model_name: str
    model_version: str
    method: Optional[str] = None
    uncertainty: Optional[float] = None
    uncertainty_kind: str


class MoleculeOut(BaseModel):
    id: int
    created_at: str
    name: Optional[str]
    input_kind: str
    input_value: str
    canonical_smiles: str
    inchikey: Optional[str]
    formula: str
    source_label: str
    source_ref: Optional[str]
    descriptors: list[DescriptorItem]
    flags: dict[str, Any]
    created: bool = True  # False when the import deduped onto an existing row


class HealthOut(BaseModel):
    status: str
    app_version: str
    code_version: str
    rdkit_version: str
    db_path: str
    disk_free_gb: float
    disclaimer: str


class SeedsOut(BaseModel):
    names: list[str]
    note: str

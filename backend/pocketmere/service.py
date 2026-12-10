"""Import orchestration: parse -> descriptors -> store, with provenance.

Kept HTTP-free so it is unit-testable and reusable from a CLI or batch path.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from . import chem, store
from .seeds import resolve_name


def import_molecule(conn: sqlite3.Connection, kind: str, value: str, name: str | None = None) -> dict[str, Any]:
    """Parse, compute the labelled descriptor panel, persist, and return the row.

    On an InChIKey dedupe the existing molecule is returned (``created=False``)
    and no duplicate prediction rows are written; the import attempt is still
    recorded in the provenance trail (handled inside ``store.upsert_molecule``).
    """
    parsed = chem.parse(kind, value, name)

    if kind == "name":
        seed = resolve_name(value)
        source_label = seed.source_label if seed else "user-input"
        source_ref = seed.source_ref if seed else None
    else:
        source_label = "user-input"
        source_ref = None

    descriptor_items = chem.descriptors(parsed.mol)
    flags = chem.drug_likeness_flags(descriptor_items)

    mid, created = store.upsert_molecule(
        conn,
        name=parsed.display_name,
        input_kind=kind,
        input_value=value,
        canonical_smiles=parsed.canonical_smiles,
        inchikey=parsed.inchikey,
        formula=parsed.formula,
        descriptors=descriptor_items,
        flags=flags,
        source_label=source_label,
        source_ref=source_ref,
    )

    if created:
        run_id = store.add_run(
            conn,
            kind="descriptors",
            params={"descriptor_set": "m1-core", "canonical_smiles": parsed.canonical_smiles},
            molecule_id=mid,
            rdkit_version=chem.RDKIT_VERSION,
        )
        for item in descriptor_items:
            store.add_prediction(conn, run_id, mid, item)

    row = store.get_molecule(conn, mid)
    assert row is not None
    row["created"] = created
    return row


def compute_admet(conn: sqlite3.Connection, molecule_id: int, backend: str = "baseline") -> dict[str, Any]:
    """Compute + persist ADMET predictions for a stored molecule. Returns rich items.

    Lazy: imports the ML registry only when called, so the base app needs no ML deps.
    """
    from .ml import registry
    from .ml.base import ENDPOINTS

    mol = store.get_molecule(conn, molecule_id)
    if mol is None:
        raise KeyError(molecule_id)

    predictor = registry.get_predictor(backend)
    ready = predictor.endpoints()
    if not ready:
        return {"backend": backend, "ready": False, "predictions": [],
                "note": "No trained models for this backend. Run `pocketmere train-admet`."}

    run_id = store.add_run(
        conn, kind="admet",
        params={"backend": backend, "canonical_smiles": mol["canonical_smiles"]},
        molecule_id=molecule_id, rdkit_version="",
    )
    rich = []
    for endpoint in ENDPOINTS:
        if endpoint in ready:
            pred = predictor.predict(mol["canonical_smiles"], endpoint)
            store.add_prediction(conn, run_id, molecule_id, pred.to_item())
            rich.append(pred.to_rich())
    return {"backend": backend, "ready": True, "predictions": rich}

"""Target-library import/reload orchestration (M3-2).

import_target: fetch (once) a ChEMBL target + its known ligands + an RCSB
structure, cache everything with provenance, derive a pocket box from the
co-crystal ligand, and write the DB rows. load_target: read it all back from
the DB + cache, offline. Nothing is invented; unavailable pieces are reported,
not substituted.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from .. import config, store
from . import sources, structure


def _target_fields(rec: dict[str, Any]) -> dict[str, Any]:
    comps = rec.get("target_components") or []
    accession = comps[0].get("accession") if comps else None
    return {
        "chembl_target_id": rec.get("target_chembl_id"),
        "uniprot_accession": accession,
        "pref_name": rec.get("pref_name") or rec.get("target_chembl_id") or "unknown target",
        "organism": rec.get("organism"),
        "target_type": rec.get("target_type"),
    }


def _parse_entry_meta(meta: dict[str, Any]) -> dict[str, Any]:
    title = (meta.get("struct") or {}).get("title")
    exptl = meta.get("exptl") or []
    method = exptl[0].get("method") if exptl else None
    res = (meta.get("rcsb_entry_info") or {}).get("resolution_combined") or []
    resolution = float(res[0]) if res else None
    return {"title": title, "method": method, "resolution": resolution}


def resolve_target_id(query: str, *, offline: bool, client=None, cache_dir: Path) -> str:
    """Search ChEMBL for a human target by text, return the first target id."""
    f = sources.cached_get(
        sources.chembl_target_search_url(query),
        cache_dir / "search.json", offline=offline, client=client,
    )
    data = json.loads(f.data)
    hits = data.get("targets", [])
    human = [t for t in hits if (t.get("organism") == "Homo sapiens")] or hits
    if not human:
        raise ValueError(f"No ChEMBL target found for query {query!r}")
    return human[0]["target_chembl_id"]


def import_target(
    conn: sqlite3.Connection,
    *,
    chembl_target_id: str | None = None,
    query: str | None = None,
    pdb_id: str | None = None,
    max_ligands: int = 50,
    offline: bool = False,
) -> dict[str, Any]:
    """Import a target end-to-end. Returns a summary dict (ids + what was cached)."""
    if not chembl_target_id and not query:
        raise ValueError("Provide chembl_target_id or query")

    client = None if offline else sources._client()
    try:
        # Resolve the target id, then cache its record under a stable dir.
        if not chembl_target_id:
            tmp_dir = config.targets_cache_dir() / "_search"
            chembl_target_id = resolve_target_id(query, offline=offline, client=client, cache_dir=tmp_dir)

        cache_dir = config.targets_cache_dir() / chembl_target_id
        cache_rel = f"targets/{chembl_target_id}"

        rec_f = sources.cached_get(
            sources.chembl_target_url(chembl_target_id),
            cache_dir / "chembl_target.json", offline=offline, client=client,
        )
        fields = _target_fields(json.loads(rec_f.data))
        tid, created = store.upsert_target(conn, cache_dir=cache_rel, **fields)
        store.record_provenance(
            conn, "target", tid, "fetch-chembl-record", rec_f.sha256,
            {"url": sources.chembl_target_url(chembl_target_id), "from_cache": rec_f.from_cache},
        )

        # Known ligands (bioactivity) — labelled, co-crystal flagged later.
        n_ligands = 0
        if created:  # only populate on first import; dedupe skips re-fetch
            act_f = sources.cached_get(
                sources.chembl_activities_url(chembl_target_id, limit=max_ligands),
                cache_dir / "ligands.json", offline=offline, client=client,
            )
            acts = json.loads(act_f.data).get("activities", [])
            for a in acts[:max_ligands]:
                store.add_ligand(conn, tid, {
                    "chembl_molecule_id": a.get("molecule_chembl_id"),
                    "smiles": a.get("canonical_smiles"),
                    "pref_name": a.get("molecule_pref_name"),
                    "activity_type": a.get("standard_type"),
                    "activity_value": _as_float(a.get("standard_value")),
                    "activity_unit": a.get("standard_units"),
                    "assay_chembl_id": a.get("assay_chembl_id"),
                })
                n_ligands += 1

        # Structure + pocket.
        structure_summary: dict[str, Any] | None = None
        pocket_summary: dict[str, Any] | None = None
        if pdb_id:
            cif_path = cache_dir / "structures" / f"{pdb_id.upper()}.cif"
            struct_f = sources.cached_get(
                sources.rcsb_structure_url(pdb_id, "cif"), cif_path,
                offline=offline, client=client,
            )
            meta_f = sources.cached_get(
                sources.rcsb_entry_url(pdb_id), cache_dir / "structures" / f"{pdb_id.upper()}.meta.json",
                offline=offline, client=client,
            )
            meta = _parse_entry_meta(json.loads(meta_f.data))
            sid = store.add_structure(
                conn, tid, source="PDB", source_id=pdb_id.upper(), file_format="mmcif",
                cache_path=f"{cache_rel}/structures/{pdb_id.upper()}.cif", sha256=struct_f.sha256,
                title=meta["title"], method=meta["method"], resolution=meta["resolution"],
                retrieved_at=store._now(),
            )
            structure_summary = {"structure_id": sid, "pdb_id": pdb_id.upper(), **meta,
                                 "from_cache": struct_f.from_cache}

            box = structure.cocrystal_box(cif_path)
            if box is not None:
                # record the co-crystal ligand as a ligand row too
                store.add_ligand(conn, tid, {
                    "pref_name": f"co-crystal ligand {box['ligand_code']}",
                    "is_cocrystal": True, "pdb_ligand_code": box["ligand_code"],
                })
                pid = store.add_pocket(
                    conn, tid, sid, kind="ligand_box", definition=box,
                    derived_from=box["derived_from"],
                )
                pocket_summary = {"pocket_id": pid, **box}
    finally:
        if client is not None:
            client.close()

    return {
        "target_id": tid,
        "chembl_target_id": chembl_target_id,
        "created": created,
        "fields": fields,
        "n_ligands": n_ligands,
        "structure": structure_summary,
        "pocket": pocket_summary,
        "cache_dir": cache_rel,
    }


def load_target(conn: sqlite3.Connection, target_id: int) -> dict[str, Any]:
    """Read a target and everything attached, from DB + cache (offline)."""
    target = store.get_target(conn, target_id)
    if target is None:
        raise KeyError(f"No target {target_id}")
    structures = store.structures_for_target(conn, target_id)
    for s in structures:
        s["cached"] = structure_file_path(s).exists()
    return {
        "target": target,
        "structures": structures,
        "ligands": store.ligands_for_target(conn, target_id),
        "pockets": store.pockets_for_target(conn, target_id),
    }


def structure_file_path(structure_row: dict[str, Any]) -> Path:
    """Absolute path to a cached structure file from its stored relative path.

    cache_path is like 'targets/<id>/structures/<PDB>.cif' (relative to data dir).
    """
    rel = structure_row["cache_path"]
    parts = rel.split("/")
    # drop the leading 'targets' segment: data_dir() already is <home>/data,
    # and targets_cache_dir() is <home>/data/targets.
    return config.data_dir() / Path(*parts)


def _as_float(v: Any) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None

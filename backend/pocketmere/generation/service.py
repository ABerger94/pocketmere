"""Generation service: run a generator, persist candidates as labelled
library molecules (M6, DR-0013).

Generated candidates become ordinary library molecules so ADMET (M2),
docking (M4), and ranking/report (M5) flow through unchanged — with
the model-output label carried by the candidate row and the molecule
source label.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from .. import chem, config, store
from .analog import AnalogEnumerator
from .base import GenerationParams, GeneratorUnavailable, InvalidSeed
from .reinvent4 import Reinvent4Generator

_GENERATORS = {
    AnalogEnumerator.name: AnalogEnumerator,
    Reinvent4Generator.name: Reinvent4Generator,
}

# Disk floor before a generation run writes anything (§4 pattern).
MIN_GENERATION_FREE_BYTES = 64 * 1024**2


def generators_info() -> dict[str, Any]:
    out = []
    for cls in _GENERATORS.values():
        gen = cls()
        info = gen.availability()
        out.append(info)
    return {
        "generators": out,
        "note": (
            "Generated candidates are model output: proposals from the named "
            "generator, permanently labelled with generator, seed, parameters, "
            "and parent molecule. A generated candidate carries no measured "
            "activity unless a known-ligand match is separately stated."
        ),
    }


def _resolve_seed(
    conn: sqlite3.Connection, seed_smiles: str | None, seed_molecule_id: int | None
) -> tuple[str, int | None]:
    if seed_molecule_id is not None:
        mol = store.get_molecule(conn, seed_molecule_id)
        if mol is None:
            raise KeyError(f"seed molecule {seed_molecule_id} not found")
        return mol["canonical_smiles"], seed_molecule_id
    if seed_smiles:
        return seed_smiles, None
    raise InvalidSeed("Provide seed_smiles or seed_molecule_id.")


def run_generation(
    conn: sqlite3.Connection,
    *,
    generator_name: str = AnalogEnumerator.name,
    seed_smiles: str | None = None,
    seed_molecule_id: int | None = None,
    count: int = 24,
    seed: int = 42,
    time_budget_s: float = 30.0,
) -> dict[str, Any]:
    """Run one generation job and persist run + candidates.

    Raises KeyError (seed molecule missing), InvalidSeed (422),
    GeneratorUnavailable (503). Other failures are stored run rows.
    """
    cls = _GENERATORS.get(generator_name)
    if cls is None:
        raise InvalidSeed(
            f"Unknown generator {generator_name!r} "
            f"(expected one of {sorted(_GENERATORS)})."
        )
    gen = cls()
    avail = gen.availability()
    if not avail["available"]:
        raise GeneratorUnavailable(avail["reason"])

    resolved_smiles, resolved_mol_id = _resolve_seed(conn, seed_smiles, seed_molecule_id)
    params = GenerationParams(count=count, seed=seed, time_budget_s=time_budget_s).clamped()

    # §4 disk guard before writing anything.
    config.require_free_space(MIN_GENERATION_FREE_BYTES)

    # Novelty baseline: library InChIKeys BEFORE this run writes.
    existing_keys = {
        r["inchikey"] for r in conn.execute(
            "SELECT inchikey FROM molecules WHERE inchikey IS NOT NULL"
        ).fetchall()
    }

    result = gen.generate(resolved_smiles, params)  # may raise InvalidSeed

    run_id = store.create_generation_run(
        conn,
        generator_name=gen.name,
        generator_version=gen.version,
        generator_tier=gen.tier,
        method_label=gen.method_label,
        seed_smiles=resolved_smiles,
        seed_molecule_id=resolved_mol_id,
        seed=params.seed,
        params={**params.as_dict(), "generator": gen.name,
                "method": gen.method_label},
        status=result.status,
        status_detail=result.detail,
        requested_count=params.count,
        pool_size=result.pool_size,
        rejected=result.rejected,
        elapsed_s=result.elapsed_s,
    )

    for rank, cand in enumerate(result.candidates, start=1):
        parsed = chem.parse("smiles", cand.smiles)
        descriptors = chem.descriptors(parsed.mol)
        flags = chem.drug_likeness_flags(descriptors)
        is_novel = parsed.inchikey not in existing_keys if parsed.inchikey else True
        mid, created = store.upsert_molecule(
            conn,
            name=f"generated-{run_id}-{rank}",
            input_kind="generated",
            input_value=cand.smiles,
            canonical_smiles=parsed.canonical_smiles,
            inchikey=parsed.inchikey,
            formula=parsed.formula,
            descriptors=descriptors,
            flags=flags,
            source_label=f"model-output:{gen.name}",
            source_ref=f"generation_run:{run_id}",
        )
        if created:
            desc_run = store.add_run(
                conn, kind="descriptors",
                params={"descriptor_set": "m1-core",
                        "canonical_smiles": parsed.canonical_smiles,
                        "generation_run_id": run_id},
                molecule_id=mid, rdkit_version=chem.RDKIT_VERSION,
            )
            for item in descriptors:
                store.add_prediction(conn, desc_run, mid, item)
        store.add_generation_candidate(
            conn, run_id,
            molecule_id=mid,
            rank_in_run=rank,
            transformation=cand.transformation,
            parent_smiles=cand.parent_smiles,
            similarity_to_seed=cand.similarity_to_seed,
            is_novel_vs_library=is_novel,
        )

    return load_generation_run(conn, run_id)


def load_generation_run(conn: sqlite3.Connection, run_id: int) -> dict[str, Any]:
    run = store.get_generation_run(conn, run_id)
    if run is None:
        raise KeyError(run_id)
    run["candidates"] = store.generation_candidates_for_run(conn, run_id)
    return run

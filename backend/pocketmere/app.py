"""FastAPI application (local-first, bound to 127.0.0.1 by the CLI).

Serves the JSON API under ``/api`` and, when the frontend has been built, the
static React app at ``/``. See DR-0002 for why FastAPI.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from fastapi.staticfiles import StaticFiles

from . import chem, config, store
from .disclaimers import NON_CLAIMS
from .models import (
    DockRequest,
    GenerationRequest,
    HealthOut,
    ImportRequest,
    MoleculeOut,
    PocketRequest,
    SeedsOut,
    TargetImportRequest,
)
from .seeds import seed_names
from .service import import_molecule


@asynccontextmanager
async def lifespan(app: FastAPI):
    conn = store.connect()
    store.init_db(conn)
    app.state.conn = conn
    try:
        yield
    finally:
        conn.close()


app = FastAPI(
    title="Pocketmere",
    version="0.1.0",
    description="Local-first molecular modeling for drug-discovery hypotheses (M1). " + NON_CLAIMS,
    lifespan=lifespan,
)


def _conn():
    return app.state.conn


@app.get("/api/health", response_model=HealthOut)
def health() -> HealthOut:
    ds = config.disk_status()
    return HealthOut(
        status="ok",
        app_version="0.1.0",
        code_version=config.code_version(),
        rdkit_version=chem.RDKIT_VERSION,
        db_path=str(config.db_path()),
        disk_free_gb=round(ds.free_gb, 2),
        disclaimer=NON_CLAIMS,
    )


@app.get("/api/disclaimer")
def disclaimer() -> dict[str, str]:
    return {"disclaimer": NON_CLAIMS}


@app.get("/api/seeds", response_model=SeedsOut)
def seeds() -> SeedsOut:
    return SeedsOut(
        names=seed_names(),
        note=(
            "Offline name resolution (M1) knows only these built-in seeds. "
            "Live name/structure lookup via PubChem arrives in M3. Unknown names "
            "are rejected, never guessed."
        ),
    )


@app.post("/api/molecules", response_model=MoleculeOut)
def create_molecule(req: ImportRequest) -> MoleculeOut:
    try:
        row = import_molecule(_conn(), req.kind, req.value, req.name)
    except chem.MoleculeParseError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return MoleculeOut(**row)


@app.get("/api/molecules", response_model=list[MoleculeOut])
def list_molecules() -> list[MoleculeOut]:
    rows = store.list_molecules(_conn())
    for r in rows:
        r.setdefault("created", True)
    return [MoleculeOut(**r) for r in rows]


@app.get("/api/molecules/{molecule_id}", response_model=MoleculeOut)
def get_molecule(molecule_id: int) -> MoleculeOut:
    row = store.get_molecule(_conn(), molecule_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Molecule not found.")
    row.setdefault("created", True)
    return MoleculeOut(**row)


@app.get("/api/molecules/{molecule_id}/svg")
def molecule_svg(molecule_id: int) -> Response:
    row = store.get_molecule(_conn(), molecule_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Molecule not found.")
    parsed = chem.parse("smiles", row["canonical_smiles"])
    svg = chem.to_svg(parsed.mol)
    return Response(content=svg, media_type="image/svg+xml")


@app.get("/api/admet/backends")
def admet_backends() -> dict:
    from .ml import registry
    from .ml.base import ENDPOINTS
    out = []
    for name in registry.available():
        try:
            ready = registry.get_predictor(name).endpoints()
        except Exception:
            ready = []
        out.append({"name": name, "endpoints_ready": ready})
    return {
        "backends": out,
        "all_endpoints": [{"key": k, "label": v.label, "task": v.task, "unit": v.unit}
                          for k, v in ENDPOINTS.items()],
        "note": "Predicted ADMET values are model estimates with stated uncertainty, not measured facts.",
    }


@app.post("/api/molecules/{molecule_id}/admet")
def compute_admet(molecule_id: int, backend: str = "baseline") -> dict:
    from .service import compute_admet as _compute
    try:
        return _compute(_conn(), molecule_id, backend)
    except KeyError:
        raise HTTPException(status_code=404, detail="Molecule not found.")


@app.get("/api/molecules/{molecule_id}/admet")
def get_admet(molecule_id: int) -> dict:
    if store.get_molecule(_conn(), molecule_id) is None:
        raise HTTPException(status_code=404, detail="Molecule not found.")
    preds = store.predictions_for_molecule(_conn(), molecule_id, run_kind="admet")
    return {"predictions": preds}


@app.get("/api/molecules/{molecule_id}/mol3d")
def molecule_mol3d(molecule_id: int) -> Response:
    row = store.get_molecule(_conn(), molecule_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Molecule not found.")
    parsed = chem.parse("smiles", row["canonical_smiles"])
    embedded = chem.to_mol3d(parsed.mol)
    return Response(
        content=embedded.molblock,
        media_type="chemical/x-mdl-molfile",
        headers={"X-Pocketmere-Embed-Params": str(embedded.params)},
    )


# --------------------------------------------------------------------------- #
# M3 target library
# --------------------------------------------------------------------------- #

@app.get("/api/targets")
def list_targets() -> dict:
    return {"targets": store.list_targets(_conn())}


@app.post("/api/targets/import")
def import_target(req: TargetImportRequest) -> dict:
    from .targets.service import import_target as _import
    if not req.chembl_target_id and not req.query:
        raise HTTPException(status_code=422, detail="Provide chembl_target_id or query.")
    try:
        return _import(
            _conn(), chembl_target_id=req.chembl_target_id, query=req.query,
            pdb_id=req.pdb_id, max_ligands=req.max_ligands, offline=False,
        )
    except Exception as exc:  # network/parse failures surface honestly, not as fake data
        raise HTTPException(status_code=502, detail=f"Target import failed: {exc}") from exc


@app.get("/api/targets/{target_id}")
def get_target(target_id: int) -> dict:
    from .targets.service import load_target
    try:
        return load_target(_conn(), target_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Target not found.")


@app.get("/api/targets/{target_id}/structure/{structure_id}")
def target_structure_file(target_id: int, structure_id: int) -> Response:
    from .targets.service import structure_file_path
    row = store.get_structure(_conn(), structure_id)
    if row is None or row["target_id"] != target_id:
        raise HTTPException(status_code=404, detail="Structure not found.")
    path = structure_file_path(row)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Structure not in local cache; re-import online.")
    media = "chemical/x-cif" if row["file_format"] == "mmcif" else "chemical/x-pdb"
    return Response(content=path.read_bytes(), media_type=media,
                    headers={"X-Pocketmere-Source": f"{row['source']}:{row['source_id']}"})


@app.post("/api/targets/{target_id}/pockets")
def add_target_pocket(target_id: int, req: PocketRequest) -> dict:
    if store.get_target(_conn(), target_id) is None:
        raise HTTPException(status_code=404, detail="Target not found.")
    struct = store.get_structure(_conn(), req.structure_id)
    if struct is None or struct["target_id"] != target_id:
        raise HTTPException(status_code=404, detail="Structure not found for this target.")
    pid = store.add_pocket(
        _conn(), target_id, req.structure_id, kind=req.kind,
        definition=req.definition, derived_from=req.derived_from or "manual",
    )
    return {"pocket_id": pid}


# --------------------------------------------------------------------------- #
# Docking (M4)
# --------------------------------------------------------------------------- #

@app.post("/api/targets/{target_id}/dock")
def dock_ligand(target_id: int, req: DockRequest) -> dict:
    """Dock a ligand into a stored pocket (CPU; may take tens of seconds).

    A prep/dock failure is returned as a stored run with status != 'ok' (not a
    500) so the honest failure is visible. A missing engine binary returns 503.
    """
    from .docking.engine import DockParams
    from .docking.service import EngineUnavailable, dock_into_pocket

    if store.get_target(_conn(), target_id) is None:
        raise HTTPException(status_code=404, detail="Target not found.")
    params = DockParams(exhaustiveness=req.exhaustiveness, num_modes=req.num_modes,
                        seed=req.seed, timeout_s=req.timeout_s)
    try:
        return dock_into_pocket(
            _conn(), target_id=target_id, pocket_id=req.pocket_id,
            ligand_source=req.ligand_source, ligand_ref=req.ligand_ref, params=params,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except EngineUnavailable as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Docking engine not available: {exc}. Install the pinned "
                   "AutoDock Vina executable (see engine_manifest.json).",
        )


@app.get("/api/targets/{target_id}/docking")
def list_docking_runs(target_id: int) -> dict:
    runs = store.docking_runs_for_target(_conn(), target_id)
    poses = store.poses_for_runs(_conn(), [r["id"] for r in runs])  # one query (M6)
    for r in runs:
        r["poses"] = poses.get(r["id"], [])
    return {"runs": runs}


@app.get("/api/docking/runs/{run_id}")
def get_docking_run(run_id: int) -> dict:
    from .docking.service import load_docking_run
    try:
        return load_docking_run(_conn(), run_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Docking run not found.")


@app.get("/api/docking/poses/{pose_id}/sdf")
def docking_pose_sdf(pose_id: int) -> Response:
    row = _conn().execute("SELECT * FROM docking_poses WHERE id = ?", (pose_id,)).fetchone()
    if row is None or not row["pose_sdf_path"]:
        raise HTTPException(status_code=404, detail="Pose SDF not found.")
    from .docking.service import pose_sdf_path
    path = pose_sdf_path(dict(row))
    if not path.exists():
        raise HTTPException(status_code=404, detail="Pose SDF not in local cache.")
    return Response(content=path.read_bytes(), media_type="chemical/x-mdl-sdfile")


# --------------------------------------------------------------------------- #
# Ranking + reports (M5, DR-0012)
# --------------------------------------------------------------------------- #

@app.get("/api/targets/{target_id}/ranking")
def target_ranking(target_id: int) -> dict:
    from .ranking import rank_candidates
    try:
        return rank_candidates(_conn(), target_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Target not found.")


@app.get("/api/targets/{target_id}/report.md")
def target_report(target_id: int) -> Response:
    from .ranking import render_report
    try:
        md = render_report(_conn(), target_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Target not found.")
    return Response(
        content=md,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="pocketmere-target-{target_id}-report.md"'},
    )


# --------------------------------------------------------------------------- #
# Generation (M6, DR-0013)
# --------------------------------------------------------------------------- #

@app.get("/api/generation/generators")
def generation_generators() -> dict:
    from .generation.service import generators_info
    return generators_info()


@app.post("/api/generation/runs")
def create_generation_run(req: GenerationRequest) -> dict:
    """Generate candidates from a seed molecule.

    Tier L analog enumeration runs locally; Tier P REINVENT4 returns 503
    when not installed/configured — plainly, never faked. Every candidate
    is stored as a library molecule permanently labelled model output.
    """
    from .generation.base import GeneratorUnavailable, InvalidSeed
    from .generation.service import run_generation

    try:
        return run_generation(
            _conn(), generator_name=req.generator,
            seed_smiles=req.seed_smiles, seed_molecule_id=req.seed_molecule_id,
            count=req.count, seed=req.seed, time_budget_s=req.time_budget_s,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except InvalidSeed as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except GeneratorUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.get("/api/generation/runs")
def list_generation_runs() -> dict:
    return {"runs": store.list_generation_runs(_conn())}


@app.get("/api/generation/runs/{run_id}")
def get_generation_run(run_id: int) -> dict:
    from .generation.service import load_generation_run
    try:
        return load_generation_run(_conn(), run_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Generation run not found.")


# --------------------------------------------------------------------------- #
# Static frontend (served only if built). Mounted last so /api wins.
# --------------------------------------------------------------------------- #
_FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIST), html=True), name="frontend")

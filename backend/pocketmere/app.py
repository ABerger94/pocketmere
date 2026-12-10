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
from .models import HealthOut, ImportRequest, MoleculeOut, SeedsOut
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
# Static frontend (served only if built). Mounted last so /api wins.
# --------------------------------------------------------------------------- #
_FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIST), html=True), name="frontend")

"""M6 end-to-end demo (DR-0013 exit gate).

Generate analogs from the finasteride seed (Tier L enumerator) ->
compute baseline ADMET -> dock the first N candidates into the
CHEMBL1856/7BW1 pocket (M4 pipeline, pinned Vina) -> rank with the
M5 ordering rule -> verify model-output labels survive into ranking
and report.md. Measured numbers are written to
datasets/generation/demo_results.json; failures are recorded, not
dropped.

Usage (from repo root, venv active):
    POCKETMERE_HOME=<scratch-on-disk> python tools/run_m6_demo.py [--dock 6]

Note: baseline ADMET training enforces the §4 3 GB disk floor, so
POCKETMERE_HOME must be on a real disk, not a small tmpfs.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from pocketmere import disclaimers, ranking, store  # noqa: E402
from pocketmere.docking.engine import DockParams  # noqa: E402
from pocketmere.docking.service import dock_into_pocket  # noqa: E402
from pocketmere.generation.service import run_generation  # noqa: E402
from pocketmere.service import compute_admet, import_molecule  # noqa: E402
from pocketmere.targets.service import import_target  # noqa: E402

FINASTERIDE = (
    "CC(C)(C)NC(=O)[C@H]1CC[C@H]2[C@@H]3CC[C@H]4NC(=O)C=C[C@]4(C)[C@H]3CC[C@]12C"
)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dock", type=int, default=6)
    ap.add_argument("--count", type=int, default=12)
    args = ap.parse_args()

    conn = store.connect()
    store.init_db(conn)
    out: dict = {"demo": "M6 generate -> ADMET -> dock -> ranking (DR-0013)"}

    seed_mol = import_molecule(conn, "name", "finasteride")
    t0 = time.monotonic()
    run = run_generation(
        conn, seed_molecule_id=seed_mol["id"], count=args.count,
        seed=42, time_budget_s=30.0,
    )
    out["generation"] = {
        "run_id": run["id"], "status": run["status"],
        "generator": f"{run['generator_name']} {run['generator_version']}",
        "tier": run["generator_tier"], "pool_size": run["pool_size"],
        "produced": len(run["candidates"]), "rejected": run["rejected"],
        "elapsed_s": run["elapsed_s"],
        "wall_s": round(time.monotonic() - t0, 3),
        "candidates": [
            {"rank": c["rank_in_run"], "molecule_id": c["molecule_id"],
             "smiles": c["canonical_smiles"], "formula": c["formula"],
             "transformation": c["transformation"],
             "similarity_to_seed": c["similarity_to_seed"],
             "is_novel_vs_library": c["is_novel_vs_library"],
             "is_model_output": c["is_model_output"]}
            for c in run["candidates"]
        ],
    }
    print(f"generation: {run['status']} {len(run['candidates'])} candidates "
          f"(pool {run['pool_size']}, {run['elapsed_s']}s)")

    # ADMET baseline: train any missing endpoint, then predict per candidate.
    from pocketmere.ml import registry
    from pocketmere.ml.base import ENDPOINTS

    ready = registry.get_predictor("baseline").endpoints()
    if set(ready) != set(ENDPOINTS):
        from pocketmere.ml.baseline import train_endpoint
        for endpoint in ENDPOINTS:
            if endpoint not in ready:
                print(f"training baseline/{endpoint} ...", flush=True)
                train_endpoint(endpoint)
    admet_rows = []
    for cand in run["candidates"]:
        res = compute_admet(conn, cand["molecule_id"], "baseline")
        admet_rows.append({
            "molecule_id": cand["molecule_id"], "ready": res["ready"],
            "predictions": [
                {"endpoint": p["endpoint"], "value": p["value"], "unit": p["unit"],
                 "model": f"{p['model_name']} {p['model_version']}",
                 "uncertainty": p["uncertainty"],
                 "applicability": p["applicability"]}
                for p in res["predictions"]
            ],
        })
    out["admet"] = admet_rows
    print(f"admet: {sum(1 for r in admet_rows if r['ready'])}/{len(admet_rows)} ready")

    summary = import_target(conn, chembl_target_id="CHEMBL1856", pdb_id="7BW1",
                            max_ligands=50)
    print("target import:", summary)
    target = store.get_target_by_chembl(conn, "CHEMBL1856")
    pockets = store.pockets_for_target(conn, target["id"])
    if not pockets:
        print("FAIL: no pocket derived for 7BW1")
        return 1
    pocket_id = pockets[0]["id"]

    dock_rows = []
    for cand in run["candidates"][: args.dock]:
        t0 = time.monotonic()
        dock = dock_into_pocket(
            conn, target_id=target["id"], pocket_id=pocket_id,
            ligand_source="library", ligand_ref=str(cand["molecule_id"]),
            params=DockParams(exhaustiveness=8, num_modes=9, seed=42, timeout_s=300),
        )
        poses = dock.get("poses", [])
        best = min((p["affinity_kcal_mol"] for p in poses), default=None)
        dock_rows.append({
            "molecule_id": cand["molecule_id"], "run_id": dock["id"],
            "status": dock["status"], "status_detail": dock.get("status_detail"),
            "best_affinity_kcal_mol": best, "n_poses": len(poses),
            "wall_s": round(time.monotonic() - t0, 2),
        })
        print(f"dock molecule {cand['molecule_id']}: {dock['status']} best={best}")
    out["docking"] = dock_rows

    data = ranking.rank_candidates(conn, target["id"])
    out["ranking"] = [
        {"rank": c["rank"], "label": c["label"],
         "support_class": c["support_class"],
         "best_affinity_kcal_mol": c["best_affinity_kcal_mol"],
         "uncertainty_kcal_mol": c["uncertainty_kcal_mol"],
         "adjusted_affinity_kcal_mol": c["adjusted_affinity_kcal_mol"],
         "is_model_output": c["is_model_output"],
         "generation_run_id": (c["generation"] or {}).get("run_id"),
         "flags": [f["detail"] for f in c["flags"]],
         "explanation": c["explanation"]}
        for c in data["candidates"]
    ]
    report = ranking.render_report(conn, target["id"])
    out["label_checks"] = {
        "all_ranked_candidates_model_output": all(
            c["is_model_output"] for c in data["candidates"]
        ),
        "report_mentions_model_output": "model output" in report,
        "report_language_rule_clean": disclaimers.find_unnegated_claims(report) == [],
    }
    print("label checks:", out["label_checks"])

    dest = ROOT / "datasets" / "generation" / "demo_results.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=2) + "\n")
    print("wrote", dest)
    ok = all(out["label_checks"].values()) and any(
        d["status"] == "ok" for d in dock_rows
    )
    print("DEMO", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

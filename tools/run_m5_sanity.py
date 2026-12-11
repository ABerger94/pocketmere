"""M5 sanity check runner (DR-0012 frozen method).

Docks the frozen CHEMBL1856 actives/inactives set
(datasets/ranking/sanity_chembl1856.json) into the 7BW1 pocket with the M4
pipeline, ranks with the M5 ordering rule, and scores the frozen pass
criteria: (a) median best affinity actives < inactives; (b) ROC AUC >= 0.65.
Every attempt is counted; failures are reported, not dropped.

Usage (from repo root, venv active):
    POCKETMERE_HOME=<scratch> python tools/run_m5_sanity.py
Writes datasets/ranking/sanity_results.json.
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from pocketmere import ranking, store  # noqa: E402
from pocketmere.docking.engine import DockParams  # noqa: E402
from pocketmere.docking.service import dock_into_pocket  # noqa: E402
from pocketmere.targets.service import import_target  # noqa: E402


def auc(actives: list[float], inactives: list[float]) -> float:
    """ROC AUC with lower affinity = more active-like; ties count 0.5."""
    wins = 0.0
    for a in actives:
        for i in inactives:
            wins += 1.0 if a < i else 0.5 if a == i else 0.0
    return wins / (len(actives) * len(inactives))


def main() -> int:
    frozen = json.loads((ROOT / "datasets/ranking/sanity_chembl1856.json").read_text())
    conn = store.connect()
    store.init_db(conn)
    summary = import_target(
        conn, chembl_target_id="CHEMBL1856", pdb_id="7BW1", max_ligands=50,
    )
    print("import:", summary)
    target = store.get_target_by_chembl(conn, "CHEMBL1856")
    pockets = store.pockets_for_target(conn, target["id"])
    if not pockets:
        print("FAIL: no pocket derived for 7BW1")
        return 1
    pocket_id = pockets[0]["id"]

    results = []
    for cls in ("actives", "inactives"):
        for entry in frozen[cls]:
            run = dock_into_pocket(
                conn, target_id=target["id"], pocket_id=pocket_id,
                ligand_source="smiles", ligand_ref=entry["smiles"],
                params=DockParams(exhaustiveness=8, num_modes=9, seed=42, timeout_s=300),
            )
            best = min((p["affinity_kcal_mol"] for p in run["poses"]), default=None)
            from rdkit import Chem
            mol = Chem.MolFromSmiles(entry["smiles"])
            row = {
                "class": cls[:-1],  # active / inactive
                "chembl_molecule_id": entry["chembl_molecule_id"],
                "pref_name": entry.get("pref_name"),
                "median_pchembl": entry["median_pchembl"],
                "heavy_atoms": mol.GetNumHeavyAtoms() if mol else None,
                "dock_status": run["status"],
                "status_detail": run["status_detail"],
                "best_affinity_kcal_mol": best,
                "n_poses": len(run["poses"]),
            }
            results.append(row)
            print(row)

    ranked = ranking.rank_candidates(conn, target["id"])
    rank_by_smiles = {c["smiles"]: c["rank"] for c in ranked["candidates"]}
    for row, entry in zip(results, frozen["actives"] + frozen["inactives"]):
        row["m5_rank"] = rank_by_smiles.get(entry["smiles"])

    act = [r["best_affinity_kcal_mol"] for r in results
           if r["class"] == "active" and r["best_affinity_kcal_mol"] is not None]
    ina = [r["best_affinity_kcal_mol"] for r in results
           if r["class"] == "inactive" and r["best_affinity_kcal_mol"] is not None]
    med_act = statistics.median(act) if act else None
    med_ina = statistics.median(ina) if ina else None
    auc_val = auc(act, ina) if act and ina else None
    passed = bool(
        med_act is not None and med_ina is not None and auc_val is not None
        and med_act < med_ina and auc_val >= 0.65
    )
    out = {
        "method": "DR-0012 frozen: CHEMBL1856 IC50 median pChEMBL actives>=7.5, "
                  "inactives<=5.5, first 6 each by numeric ChEMBL id; Vina 1.2.5 "
                  "exhaustiveness 8 seed 42 into 7BW1 pocket",
        "pass_criteria": "median best affinity actives < inactives AND ROC AUC >= 0.65",
        "n_attempted": len(results),
        "n_docked_ok": sum(1 for r in results if r["dock_status"] == "ok"),
        "median_best_affinity_actives": med_act,
        "median_best_affinity_inactives": med_ina,
        "roc_auc": auc_val,
        "passed": passed,
        "results": results,
    }
    dest = ROOT / "datasets/ranking/sanity_results.json"
    dest.write_text(json.dumps(out, indent=2))
    print(json.dumps({k: out[k] for k in out if k != "results"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

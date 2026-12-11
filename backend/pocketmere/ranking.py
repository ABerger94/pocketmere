"""M5 ranking + honest report (design doc §3.4, DR-0012).

Candidates are distinct ligands docked against one target. Every component
— predicted effect, uncertainty, evidence quality, adverse-property flags —
is reported individually; there is no composite score. Ordering is support
class first, then uncertainty-adjusted affinity, so a poorly supported
large effect does not outrank a smaller robust result (and when a better
raw score is demoted, the row carries a written explanation).

Support class is BINDING evidence only (DR-0014): measured activity,
replicated docking, single adequate run, thin run. ADMET predictions
describe properties, not binding, so they never raise support class;
they are reported separately as property_coverage and are not an
ordering input.
"""

from __future__ import annotations

import sqlite3
import statistics
from datetime import datetime, timezone
from typing import Any

from . import config, store
from .disclaimers import NON_CLAIMS

SUPPORT_ORDER = {"measured": 0, "robust": 1, "moderate": 2, "thin": 3, "unranked": 4}

# Adverse-flag triage thresholds (DR-0012; heuristics, stated wherever shown).
ADMET_FLAG_THRESHOLD = 0.5
LIPINSKI_FLAG_VIOLATIONS = 2
POSE_SPREAD_CAP = 3.0

# ADMET endpoints tracked for property coverage (ml/base.py ENDPOINTS).
ADMET_ENDPOINTS = ("solubility", "caco2", "herg", "ames")

METHOD_NOTE = (
    "Ordering: binding-support class first (measured > robust > moderate > "
    "thin), then uncertainty-adjusted affinity (best Vina affinity + reported "
    "uncertainty). Support class depends only on binding evidence: measured "
    "activity, replicated docking (>= 2 successful runs), a single adequate "
    "run, or a thin run. ADMET predictions describe properties, not binding, "
    "so they never raise support class and are not an ordering input; they "
    "are reported separately as property coverage (complete/partial/missing "
    "across solubility, Caco-2, hERG, Ames). Reported uncertainty = "
    "max(pose spread / 2, replicate spread) in kcal/mol; it is a stated "
    "heuristic for score stability, not a calibrated error bar. "
    "Adverse-flag thresholds are triage heuristics: predicted hERG or Ames "
    "probability >= 0.5, Lipinski violations >= 2, Veber fail. Missing ADMET "
    "is reported as missing evidence. No composite score is computed."
)


def _property_coverage(admet: list[dict[str, Any]]) -> dict[str, Any]:
    present = sorted({p["endpoint"] for p in admet} & set(ADMET_ENDPOINTS))
    missing = [e for e in ADMET_ENDPOINTS if e not in present]
    status = (
        "complete" if not missing else "partial" if present else "missing"
    )
    return {
        "status": status,
        "endpoints_present": present,
        "endpoints_missing": missing,
        "n_present": len(present),
        "n_total": len(ADMET_ENDPOINTS),
    }


def _candidate_key(run: dict[str, Any]) -> str:
    src, ref = run["ligand_source"], run["ligand_ref"]
    if src.startswith("library"):
        # service stores 'library:<id>' or plain 'library' + ref=id; normalize.
        mol_id = src.split(":", 1)[1] if ":" in src else ref
        return f"library:{mol_id}"
    if src.startswith("cocrystal"):
        code = src.split(":", 1)[1] if ":" in src else ref
        return f"cocrystal:{code}"
    return f"smiles:{ref}"


def _latest_admet(conn: sqlite3.Connection, molecule_id: int) -> list[dict[str, Any]]:
    """Latest stored ADMET prediction per endpoint for a molecule."""
    preds = store.predictions_for_molecule(conn, molecule_id, run_kind="admet")
    latest: dict[str, dict[str, Any]] = {}
    for p in preds:  # ordered by id; later rows overwrite
        latest[p["endpoint"]] = p
    return [latest[k] for k in sorted(latest)]


def _flags(molecule: dict[str, Any] | None, admet: list[dict[str, Any]]) -> list[dict[str, Any]]:
    flags: list[dict[str, Any]] = []
    for p in admet:
        if p["endpoint"] in ("herg", "ames") and p["value"] is not None \
                and p["value"] >= ADMET_FLAG_THRESHOLD:
            label = "hERG blockade" if p["endpoint"] == "herg" else "Ames mutagenicity"
            flags.append({
                "kind": f"admet_{p['endpoint']}",
                "detail": f"predicted {label} probability {p['value']:.3f} "
                          f">= {ADMET_FLAG_THRESHOLD} ({p['model_name']} {p['model_version']})",
                "value": p["value"], "threshold": ADMET_FLAG_THRESHOLD,
            })
    if molecule is not None:
        lip = molecule["flags"].get("lipinski", {})
        if lip.get("violations", 0) >= LIPINSKI_FLAG_VIOLATIONS:
            flags.append({
                "kind": "lipinski",
                "detail": f"Lipinski violations {lip['violations']} >= {LIPINSKI_FLAG_VIOLATIONS}",
                "value": lip["violations"], "threshold": LIPINSKI_FLAG_VIOLATIONS,
            })
        veb = molecule["flags"].get("veber", {})
        if veb and not veb.get("passes", True):
            flags.append({
                "kind": "veber",
                "detail": "Veber check failed (rotatable bonds <= 10 and TPSA <= 140 A^2)",
                "value": None, "threshold": None,
            })
    return flags


def rank_candidates(conn: sqlite3.Connection, target_id: int) -> dict[str, Any]:
    """Ranked shortlist for a target (DR-0012). Raises KeyError if no target."""
    target = store.get_target(conn, target_id)
    if target is None:
        raise KeyError(target_id)

    runs = store.docking_runs_for_target(conn, target_id, limit=1000)
    ligands = store.ligands_for_target(conn, target_id)
    measured_by_smiles = {
        lig["smiles"]: lig for lig in ligands
        if lig.get("smiles") and lig.get("activity_value") is not None
    }
    molecules_by_smiles = {
        m["canonical_smiles"]: m for m in store.list_molecules(conn, limit=1000)
    }

    poses_by_run = store.poses_for_runs(conn, [r["id"] for r in runs])  # one query (M6)
    groups: dict[str, list[dict[str, Any]]] = {}
    for run in runs:
        run = dict(run)
        run["poses"] = poses_by_run.get(run["id"], [])
        groups.setdefault(_candidate_key(run), []).append(run)

    candidates: list[dict[str, Any]] = []
    for key, cand_runs in groups.items():
        ok_runs = [r for r in cand_runs if r["status"] == "ok" and r["poses"]]
        failed = [r for r in cand_runs if r not in ok_runs]

        # Identity / molecule attachment.
        molecule = None
        smiles = None
        label = key
        if key.startswith("library:"):
            molecule = store.get_molecule(conn, int(key.split(":", 1)[1]))
            if molecule:
                smiles = molecule["canonical_smiles"]
                label = molecule["name"] or molecule["formula"]
        elif key.startswith("smiles:"):
            smiles = key.split(":", 1)[1]
            label = smiles
            molecule = molecules_by_smiles.get(smiles)
            if molecule:
                label = molecule["name"] or smiles
        measured = measured_by_smiles.get(smiles) if smiles else None
        admet = _latest_admet(conn, molecule["id"]) if molecule else []
        # M6 model-output label (DR-0013): candidate row is the label of
        # record; it survives molecule dedupe and rides into ranking/report.
        generation = (
            store.generation_origin_for_molecule(conn, molecule["id"])
            if molecule else None
        )

        base: dict[str, Any] = {
            "candidate_key": key,
            "label": label,
            "smiles": smiles,
            "molecule_id": molecule["id"] if molecule else None,
            "molecule_matched": molecule is not None,
            "n_runs": len(cand_runs),
            "n_successful_runs": len(ok_runs),
            "failed_runs": [
                {"run_id": r["id"], "status": r["status"],
                 "status_detail": r["status_detail"]} for r in failed
            ],
            "admet": [
                {"endpoint": p["endpoint"], "value": p["value"], "unit": p["unit"],
                 "model_name": p["model_name"], "model_version": p["model_version"],
                 "uncertainty": p["uncertainty"],
                 "uncertainty_kind": p["uncertainty_kind"]} for p in admet
            ],
            "admet_status": "computed" if admet else "not computed (missing evidence)",
            "property_coverage": _property_coverage(admet),
            "descriptors": molecule["descriptors"] if molecule else [],
            "flags": _flags(molecule, admet),
            "measured_activity": (
                {"activity_type": measured["activity_type"],
                 "activity_value": measured["activity_value"],
                 "activity_unit": measured["activity_unit"],
                 "chembl_molecule_id": measured["chembl_molecule_id"],
                 "assay_chembl_id": measured["assay_chembl_id"]}
                if measured else None
            ),
            "review_state": "unreviewed",
            "explanation": None,
            "is_model_output": generation is not None,
            "generation": generation,
        }

        if not ok_runs:
            base.update({
                "support_class": "unranked",
                "best_affinity_kcal_mol": None,
                "uncertainty_kcal_mol": None,
                "adjusted_affinity_kcal_mol": None,
                "explanation": "No successful docking run; listed without a score "
                               "rather than given an invented one.",
            })
            candidates.append(base)
            continue

        per_run_best = [min(p["affinity_kcal_mol"] for p in r["poses"]) for r in ok_runs]
        best_idx = min(range(len(ok_runs)), key=lambda i: per_run_best[i])
        best_run, best_affinity = ok_runs[best_idx], per_run_best[best_idx]
        affinities = [p["affinity_kcal_mol"] for p in best_run["poses"]]
        pose_spread = min(max(affinities) - min(affinities), POSE_SPREAD_CAP)
        replicate_spread = (
            statistics.pstdev(per_run_best) if len(per_run_best) > 1 else None
        )
        uncertainty = max(pose_spread / 2, replicate_spread or 0.0)

        # Binding evidence only (DR-0014): ADMET must not raise support.
        if measured:
            support = "measured"
        elif len(ok_runs) >= 2:
            support = "robust"
        elif (best_run.get("exhaustiveness") or 0) < 8 or len(affinities) < 2:
            support = "thin"
        else:
            support = "moderate"

        base.update({
            "support_class": support,
            "best_affinity_kcal_mol": best_affinity,
            "best_run_id": best_run["id"],
            "engine": f"{best_run['engine_name']} {best_run['engine_version']}",
            "pose_spread_kcal_mol": round(pose_spread, 4),
            "replicate_spread_kcal_mol": (
                round(replicate_spread, 4) if replicate_spread is not None else None
            ),
            "replicate_note": (
                None if replicate_spread is not None
                else "single successful run — replicate spread unknown"
            ),
            "uncertainty_kcal_mol": round(uncertainty, 4),
            "adjusted_affinity_kcal_mol": round(best_affinity + uncertainty, 4),
        })
        candidates.append(base)

    def sort_key(c: dict[str, Any]):
        return (
            SUPPORT_ORDER[c["support_class"]],
            c["adjusted_affinity_kcal_mol"] if c["adjusted_affinity_kcal_mol"] is not None else 0.0,
            c["best_affinity_kcal_mol"] if c["best_affinity_kcal_mol"] is not None else 0.0,
            c["label"],
        )

    candidates.sort(key=sort_key)

    # Written explanation wherever a better raw score sits below a worse one.
    for i, cand in enumerate(candidates):
        if cand["best_affinity_kcal_mol"] is None:
            continue
        for above in candidates[:i]:
            if above["best_affinity_kcal_mol"] is None:
                continue
            if cand["best_affinity_kcal_mol"] < above["best_affinity_kcal_mol"]:
                reasons = []
                if SUPPORT_ORDER[cand["support_class"]] > SUPPORT_ORDER[above["support_class"]]:
                    reasons.append(
                        f"support class '{cand['support_class']}' ranks below "
                        f"'{above['support_class']}'"
                    )
                if cand["uncertainty_kcal_mol"] > above["uncertainty_kcal_mol"]:
                    reasons.append(
                        f"uncertainty penalty {cand['uncertainty_kcal_mol']:.2f} vs "
                        f"{above['uncertainty_kcal_mol']:.2f} kcal/mol"
                    )
                cand["explanation"] = (
                    f"Raw affinity {cand['best_affinity_kcal_mol']:.2f} kcal/mol is better "
                    f"than '{above['label']}' ({above['best_affinity_kcal_mol']:.2f}) but "
                    f"ordered below it: " + ("; ".join(reasons) or "ordering rule (DR-0012)") + "."
                )
                break

    for rank, cand in enumerate(candidates, start=1):
        cand["rank"] = rank if cand["support_class"] != "unranked" else None

    return {
        "target": target,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "code_version": config.code_version(),
        "method": METHOD_NOTE,
        "candidates": candidates,
        "disclaimer": NON_CLAIMS,
    }


def render_report(conn: sqlite3.Connection, target_id: int) -> str:
    """Markdown honest report for a target's shortlist (DR-0012 decision 3)."""
    data = rank_candidates(conn, target_id)
    t = data["target"]
    lines = [
        f"# Pocketmere shortlist report — {t['pref_name']}",
        "",
        f"- Target: {t['pref_name']}"
        + (f" ({t['chembl_target_id']})" if t.get("chembl_target_id") else "")
        + (f", {t['organism']}" if t.get("organism") else "")
        + (f", UniProt {t['uniprot_accession']}" if t.get("uniprot_accession") else ""),
        f"- Generated: {data['generated_at']} · code {data['code_version']} · "
        f"review state: unreviewed",
        "",
        "## Methods",
        "",
        data["method"],
        "",
        "Predicted effect is the best AutoDock Vina affinity (kcal/mol) across "
        "successful docking runs stored for this target; full run parameters, "
        "seeds, and input hashes are in the project store. ADMET values are "
        "model estimates with stated uncertainty. Measured activity, where "
        "shown, is recorded bioactivity from the target library import.",
        "",
        "Candidates marked model output were proposed by the named generator "
        "(run id stated); the label is permanent and no measured activity is "
        "implied by generation, docking, or ranking.",
        "",
        "## Ranked candidates",
        "",
        "| Rank | Candidate | Binding support | Property coverage | Best affinity "
        "(kcal/mol) | Uncertainty (kcal/mol) | Adjusted (kcal/mol) | Flags |",
        "|---|---|---|---|---|---|---|---|",
    ]
    ranked = [c for c in data["candidates"] if c["support_class"] != "unranked"]
    unranked = [c for c in data["candidates"] if c["support_class"] == "unranked"]
    if not ranked:
        lines.append("| — | No successfully docked candidates yet | — | — | — | — | — | — |")
    for c in ranked:
        flags = "; ".join(f["detail"] for f in c["flags"]) or "none recorded"
        label = c["label"]
        if c.get("is_model_output") and c.get("generation"):
            g = c["generation"]
            label += f" [model output: {g['generator_name']}, run {g['run_id']}]"
        lines.append(
            f"| {c['rank']} | {label} | {c['support_class']} | "
            f"{c['property_coverage']['status']} "
            f"({c['property_coverage']['n_present']}/{c['property_coverage']['n_total']}) | "
            f"{c['best_affinity_kcal_mol']:.3f} ({c['engine']}, run {c['best_run_id']}) | "
            f"{c['uncertainty_kcal_mol']:.3f} | {c['adjusted_affinity_kcal_mol']:.3f} | {flags} |"
        )
    lines += ["", "## Candidate detail", ""]
    for c in ranked:
        lines.append(f"### {c['rank']}. {c['label']} ({c['support_class']})")
        if c.get("is_model_output") and c.get("generation"):
            g = c["generation"]
            lines.append(
                f"- Origin: model output from {g['generator_name']} "
                f"{g['generator_version']} (tier {g['generator_tier']}, "
                f"generation run {g['run_id']}, seed {g['seed']}); "
                f"transformation: {g['transformation']}; "
                f"parent SMILES: `{g['parent_smiles']}`"
            )
        if c["smiles"]:
            lines.append(f"- SMILES: `{c['smiles']}`")
        lines.append(
            f"- Docking: {c['n_successful_runs']} successful / {c['n_runs']} runs; "
            f"pose spread {c['pose_spread_kcal_mol']:.3f} kcal/mol; "
            + (f"replicate spread {c['replicate_spread_kcal_mol']:.3f} kcal/mol"
               if c["replicate_spread_kcal_mol"] is not None
               else c["replicate_note"] or "")
        )
        if c["measured_activity"]:
            m = c["measured_activity"]
            lines.append(
                f"- Measured activity: {m['activity_type']} {m['activity_value']} "
                f"{m['activity_unit']} ({m['chembl_molecule_id']}, assay {m['assay_chembl_id']})"
            )
        cov = c["property_coverage"]
        lines.append(
            f"- ADMET: {c['admet_status']}; property coverage: {cov['status']} "
            f"({cov['n_present']}/{cov['n_total']} endpoints"
            + (f"; missing: {', '.join(cov['endpoints_missing'])}"
               if cov["endpoints_missing"] else "")
            + "). Property coverage does not affect binding support or ordering."
        )
        for p in c["admet"]:
            unc = f" ± {p['uncertainty']}" if p["uncertainty"] is not None else ""
            lines.append(
                f"  - {p['endpoint']}: {p['value']} {p['unit']}{unc} "
                f"({p['model_name']} {p['model_version']})"
            )
        for f in c["flags"]:
            lines.append(f"- Flag: {f['detail']}")
        if c["explanation"]:
            lines.append(f"- Ordering note: {c['explanation']}")
        lines.append("")
    if unranked:
        lines += ["## Unranked candidates (no successful dock)", ""]
        for c in unranked:
            reasons = "; ".join(
                f"run {f['run_id']}: {f['status']}"
                + (f" ({f['status_detail']})" if f["status_detail"] else "")
                for f in c["failed_runs"]
            ) or "no runs"
            origin = ""
            if c.get("is_model_output") and c.get("generation"):
                g = c["generation"]
                origin = f" [model output: {g['generator_name']}, run {g['run_id']}]"
            lines.append(f"- {c['label']}{origin}: {reasons}. No score is reported.")
        lines.append("")
    lines += ["## Non-claims", "", NON_CLAIMS, ""]
    return "\n".join(lines)

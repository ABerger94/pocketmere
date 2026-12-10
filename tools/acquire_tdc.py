"""One-time TDC ADMET data acquisition — run in an ISOLATED env, NOT the app venv.

Pocketmere has no dependency on PyTDC (DR-0006: it pins rdkit<2024.3.1 /
numpy<2.0.0, which would break the app's RDKit 2026.9.3). This standalone tool is
run once, under a separate Python (3.11/3.12) with a lightweight older PyTDC, to
fetch the 4 ADMET endpoints using TDC's official benchmark split and freeze them
to CSV with hashes. The app then reads only the frozen CSVs; it never imports tdc.

Usage (from repo root, with an isolated interpreter that has PyTDC installed):
    python tools/acquire_tdc.py

Outputs, per endpoint, under datasets/tdc/<endpoint>/:
    train.csv  valid.csv  test.csv   (columns: id,smiles,y)
    split.json  (tdc name, task, split method, row counts, sha256 of each csv)

§8: the test split is TDC's official held-out benchmark split, frozen before any
modelling. train_val is split into train/valid with a fixed seed (recorded).
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "datasets" / "tdc"
DOWNLOAD = REPO / ".tdc_download"  # scratch; gitignored

# endpoint key -> (TDC benchmark name, task, unit)
ENDPOINTS = {
    "solubility": ("Solubility_AqSolDB", "regression", "log(mol/L)"),
    "caco2": ("Caco2_Wang", "regression", "log(10^-6 cm/s)"),
    "herg": ("hERG", "classification", "probability(blocker)"),
    "ames": ("AMES", "classification", "probability(mutagenic)"),
}

VALID_FRACTION = 0.1
SPLIT_SEED = 1


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    h.update(p.read_bytes())
    return h.hexdigest()


def main() -> int:
    try:
        from tdc.benchmark_group import admet_group
    except Exception as exc:  # pragma: no cover
        print(f"PyTDC not importable in this interpreter: {exc}", file=sys.stderr)
        print("Run this with an ISOLATED env (python3.11) that has PyTDC installed.", file=sys.stderr)
        return 2

    import pandas as pd

    DOWNLOAD.mkdir(parents=True, exist_ok=True)
    group = admet_group(path=str(DOWNLOAD))

    for key, (tdc_name, task, unit) in ENDPOINTS.items():
        print(f"== {key} ({tdc_name}, {task}) ==")
        bench = group.get(tdc_name)
        train_val = bench["train_val"].rename(columns={"Drug_ID": "id", "Drug": "smiles", "Y": "y"})
        test = bench["test"].rename(columns={"Drug_ID": "id", "Drug": "smiles", "Y": "y"})

        # Deterministic train/valid split of the official train_val (test untouched).
        tv = train_val.sample(frac=1.0, random_state=SPLIT_SEED).reset_index(drop=True)
        n_valid = max(1, int(len(tv) * VALID_FRACTION))
        valid = tv.iloc[:n_valid]
        train = tv.iloc[n_valid:]

        dest = OUT / key
        dest.mkdir(parents=True, exist_ok=True)
        cols = ["id", "smiles", "y"]
        for split_name, df in [("train", train), ("valid", valid), ("test", test)]:
            df[cols].to_csv(dest / f"{split_name}.csv", index=False)

        split = {
            "endpoint": key,
            "tdc_name": tdc_name,
            "task": task,
            "unit": unit,
            "source": "Therapeutics Data Commons (TDC) ADMET Benchmark Group",
            "official_test_split": True,
            "train_valid_split": {"method": "random", "valid_fraction": VALID_FRACTION, "seed": SPLIT_SEED},
            "rows": {"train": len(train), "valid": len(valid), "test": len(test)},
            "sha256": {s: sha256_file(dest / f"{s}.csv") for s in ("train", "valid", "test")},
        }
        (dest / "split.json").write_text(json.dumps(split, indent=2))
        print(f"   rows train/valid/test = {len(train)}/{len(valid)}/{len(test)}")

    print("done ->", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Tier P REINVENT4 adapter (M6, DR-0013 decision 4).

Interface only: REINVENT4 is an external, separately installed tool
with its own model files. Pocketmere writes its sampling-mode TOML
config, invokes it as a subprocess with a timeout, and parses the
output CSV. If the executable or a model file is not configured,
availability reports that plainly and generation raises
GeneratorUnavailable (HTTP 503) — output is never faked and never
silently substituted with the Tier L enumerator under this name.

Configuration (environment):
- ``POCKETMERE_REINVENT4``: path to the ``reinvent`` executable
  (else ``reinvent`` is looked up on PATH).
- ``POCKETMERE_REINVENT4_MODEL``: path to a REINVENT4 prior/agent
  model file (``.model``). Required — a prior is a real dependency.
"""

from __future__ import annotations

import csv
import io
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from .. import config
from .base import (
    MAX_SEED_SMILES_CHARS,
    GeneratedCandidate,
    GenerationParams,
    GenerationResult,
    GeneratorUnavailable,
    InvalidSeed,
)

GENERATOR_NAME = "reinvent4"
GENERATOR_VERSION = "external (unprobed)"
METHOD_LABEL = "REINVENT4 sampling (Tier P, external tool; model output)"

MAX_OUTPUT_BYTES = 5 * 1024 * 1024
MAX_OUTPUT_ROWS = 10_000


def _executable() -> str | None:
    env = os.environ.get("POCKETMERE_REINVENT4")
    if env:
        p = Path(env).expanduser()
        return str(p) if p.exists() else None
    return shutil.which("reinvent")


def _model_file() -> str | None:
    env = os.environ.get("POCKETMERE_REINVENT4_MODEL")
    if env and Path(env).expanduser().exists():
        return str(Path(env).expanduser())
    return None


def render_config(*, model_file: str, smiles_file: Path, output_csv: Path,
                  num_smiles: int, temperature: float = 1.0) -> str:
    """REINVENT4 sampling-mode TOML (documented shape, DR-0013)."""
    return (
        'run_type = "sampling"\n'
        'device = "cpu"\n'
        "\n"
        "[parameters]\n"
        f'model_file = "{model_file}"\n'
        f'smiles_file = "{smiles_file}"\n'
        f'output_file = "{output_csv}"\n'
        f"num_smiles = {int(num_smiles)}\n"
        f"temperature = {float(temperature)}\n"
    )


def parse_output_csv(text: str, parent_smiles: str) -> tuple[list[GeneratedCandidate], dict[str, int]]:
    """Parse REINVENT4 sampling CSV. Invalid rows counted, never repaired."""
    from rdkit import Chem

    rejected: dict[str, int] = {}
    candidates: list[GeneratedCandidate] = []
    seen: set[str] = set()
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        return [], {"no_header": 1}
    smiles_col = next((f for f in reader.fieldnames if f.strip().lower() == "smiles"), None)
    if smiles_col is None:
        return [], {"no_smiles_column": 1}
    for i, row in enumerate(reader):
        if i >= MAX_OUTPUT_ROWS:
            rejected["row_cap"] = rejected.get("row_cap", 0) + 1
            break
        raw = (row.get(smiles_col) or "").strip()
        mol = Chem.MolFromSmiles(raw) if raw else None
        if mol is None or len(Chem.GetMolFrags(mol)) != 1:
            rejected["invalid_smiles"] = rejected.get("invalid_smiles", 0) + 1
            continue
        canonical = Chem.MolToSmiles(mol)
        if canonical in seen:
            rejected["duplicate"] = rejected.get("duplicate", 0) + 1
            continue
        seen.add(canonical)
        candidates.append(GeneratedCandidate(
            smiles=canonical,
            transformation="REINVENT4 sampling (external model output)",
            parent_smiles=parent_smiles,
            similarity_to_seed=None,
        ))
    return candidates, rejected


class Reinvent4Generator:
    name = GENERATOR_NAME
    version = GENERATOR_VERSION
    tier = "P"
    method_label = METHOD_LABEL

    def availability(self) -> dict[str, Any]:
        exe = _executable()
        model = _model_file()
        if exe is None:
            reason = (
                "REINVENT4 executable not found (set POCKETMERE_REINVENT4 or "
                "install `reinvent` on PATH). Tier P generation is unavailable; "
                "the Tier L analog enumerator remains available."
            )
            return {"available": False, "reason": reason, "name": self.name,
                    "version": self.version, "tier": self.tier, "method": self.method_label}
        if model is None:
            reason = (
                "REINVENT4 executable found but no model file configured "
                "(set POCKETMERE_REINVENT4_MODEL to a .model prior/agent file)."
            )
            return {"available": False, "reason": reason, "name": self.name,
                    "version": self.version, "tier": self.tier, "method": self.method_label,
                    "executable": exe}
        return {"available": True, "reason": None, "name": self.name,
                "version": self.version, "tier": self.tier, "method": self.method_label,
                "executable": exe, "model_file": model}

    def generate(self, seed_smiles: str, params: GenerationParams) -> GenerationResult:
        params = params.clamped()
        start = time.monotonic()
        if not seed_smiles or len(seed_smiles) > MAX_SEED_SMILES_CHARS:
            raise InvalidSeed(
                f"Seed SMILES missing or longer than {MAX_SEED_SMILES_CHARS} characters."
            )
        from rdkit import Chem

        seed_mol = Chem.MolFromSmiles(seed_smiles)
        if seed_mol is None:
            raise InvalidSeed(f"Could not parse seed SMILES: {seed_smiles!r}")
        parent_smiles = Chem.MolToSmiles(seed_mol)

        avail = self.availability()
        if not avail["available"]:
            raise GeneratorUnavailable(avail["reason"])

        work = config.data_dir() / "generation" / "reinvent4"
        work.mkdir(parents=True, exist_ok=True)
        stamp = f"run-{int(start * 1000)}-seed{params.seed}"
        run_dir = work / stamp
        run_dir.mkdir(parents=True, exist_ok=True)
        smiles_file = run_dir / "seed.smi"
        output_csv = run_dir / "sampled.csv"
        config_path = run_dir / "config.toml"
        smiles_file.write_text(parent_smiles + "\n")
        config_path.write_text(render_config(
            model_file=avail["model_file"], smiles_file=smiles_file,
            output_csv=output_csv, num_smiles=params.count,
        ))

        try:
            proc = subprocess.run(
                [avail["executable"], str(config_path)],
                capture_output=True, text=True, timeout=params.time_budget_s,
            )
        except subprocess.TimeoutExpired:
            return GenerationResult(
                status="partial_budget",
                detail=f"REINVENT4 exceeded the {params.time_budget_s}s time budget "
                       "and was stopped; no output was accepted from the partial run.",
                elapsed_s=round(time.monotonic() - start, 3),
            )
        except OSError as exc:
            return GenerationResult(
                status="error", detail=f"REINVENT4 invocation failed: {exc}",
                elapsed_s=round(time.monotonic() - start, 3),
            )

        if proc.returncode != 0:
            tail = (proc.stderr or proc.stdout or "")[-500:]
            return GenerationResult(
                status="error",
                detail=f"REINVENT4 exited {proc.returncode}: {tail}",
                elapsed_s=round(time.monotonic() - start, 3),
            )
        if not output_csv.exists():
            return GenerationResult(
                status="error",
                detail="REINVENT4 exited 0 but produced no output CSV; nothing accepted.",
                elapsed_s=round(time.monotonic() - start, 3),
            )
        if output_csv.stat().st_size > MAX_OUTPUT_BYTES:
            return GenerationResult(
                status="error",
                detail=f"REINVENT4 output exceeds the {MAX_OUTPUT_BYTES} byte cap; refused.",
                elapsed_s=round(time.monotonic() - start, 3),
            )
        candidates, rejected = parse_output_csv(
            output_csv.read_text(errors="replace"), parent_smiles
        )
        candidates = candidates[: params.count]
        return GenerationResult(
            status="ok" if candidates else "empty",
            candidates=candidates,
            detail=None if candidates else "REINVENT4 produced no valid SMILES rows.",
            rejected=rejected,
            elapsed_s=round(time.monotonic() - start, 3),
            pool_size=len(candidates),
        )

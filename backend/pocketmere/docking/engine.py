"""DockingEngine interface + Vina binary resolution (M4, DR-0010).

One interface so callers never know which engine ran. Tier L ships the Vina
subprocess backend (``vina.VinaEngine``); Tier P engines (DiffDock) can slot in
later without touching callers. The app must work fully with Tier P absent.
"""

from __future__ import annotations

import hashlib
import json
import platform
import stat
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from .. import config

_MANIFEST = Path(__file__).with_name("engine_manifest.json")


# --------------------------------------------------------------------------- #
# Value objects
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class Box:
    """Docking search box, in Ångström, in the structure's coordinate frame."""
    center: tuple[float, float, float]
    size: tuple[float, float, float]


@dataclass(frozen=True)
class DockParams:
    exhaustiveness: int = 8          # Vina default (Q2)
    num_modes: int = 9
    energy_range: float = 3.0
    seed: int = 42                   # explicit for reproducibility (§5)
    timeout_s: int = 300             # 5-min/ligand cap (Q2); 0 = no cap


@dataclass(frozen=True)
class ReceptorInput:
    pdbqt_path: Path
    sha256: str
    notes: str | None = None         # e.g. incomplete residues deleted during prep


@dataclass(frozen=True)
class LigandInput:
    pdbqt_path: Path
    sha256: str
    rdkit_mol: Any = None            # kept for pose→SDF mapping (Meeko)


@dataclass(frozen=True)
class Pose:
    mode_rank: int                   # 1 = best
    affinity_kcal_mol: float
    rmsd_lb: float | None
    rmsd_ub: float | None
    sdf: str | None = None           # pose as an SDF block, for storage/display


@dataclass
class DockResult:
    status: str                      # 'ok'|'prep_failed'|'no_pose'|'timeout'|'error'
    poses: list[Pose] = field(default_factory=list)
    detail: str | None = None
    raw_log: str | None = None


class DockingEngine(Protocol):
    """What every engine (Vina now, DiffDock later) must provide."""
    name: str
    version: str
    tier: str                        # 'L' | 'P'

    def dock(
        self, receptor: ReceptorInput, ligand: LigandInput, box: Box, params: DockParams
    ) -> DockResult: ...


# --------------------------------------------------------------------------- #
# Vina binary resolution (not pip — fetched once, verified by sha256; DR-0010)
# --------------------------------------------------------------------------- #

class EngineBinaryMissing(RuntimeError):
    """The pinned Vina executable is not available and could not be fetched."""


class EngineBinaryMismatch(RuntimeError):
    """A Vina executable was found but its sha256 does not match the manifest."""


def load_manifest() -> dict[str, Any]:
    return json.loads(_MANIFEST.read_text())


def _platform_key() -> str:
    sysname = platform.system().lower()
    if sysname.startswith("win"):
        return "win_amd64"
    if sysname == "linux":
        return "linux_x86_64"
    # macOS or anything else: not pinned here (DR-0010 pins linux + win only).
    raise EngineBinaryMissing(
        f"No pinned Vina binary for platform {platform.system()!r} "
        "(manifest pins linux_x86_64 and win_amd64)."
    )


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_vina_binary(*, offline: bool = False, fetch=None) -> tuple[Path, str]:
    """Return (path, version) of a Vina executable whose sha256 matches the
    manifest for this platform, fetching it once if missing.

    Resolution order: ``POCKETMERE_VINA`` env var, then the engines dir. The
    sha256 is always verified — a mismatch raises rather than runs an unknown
    binary. ``fetch(url, dest)`` is injected for testing; the default downloads
    via the same provenance discipline used for structures.
    """
    import os

    manifest = load_manifest()
    key = _platform_key()
    spec = manifest["binaries"][key]
    expected = spec["sha256"]
    version = manifest["version"]

    candidates: list[Path] = []
    env = os.environ.get("POCKETMERE_VINA")
    if env:
        candidates.append(Path(env).expanduser())
    candidates.append(config.engines_dir() / spec["asset"])

    for path in candidates:
        if path.exists():
            got = _sha256(path)
            if got != expected:
                raise EngineBinaryMismatch(
                    f"Vina binary at {path} has sha256 {got[:12]}… but the manifest "
                    f"pins {expected[:12]}… (v{version}). Refusing to run it."
                )
            _make_executable(path)
            return path, version

    # Not found locally. Fetch once (unless offline), then verify.
    if offline:
        raise EngineBinaryMissing(
            f"Vina executable not found (looked at {', '.join(str(c) for c in candidates)}) "
            "and offline=True. Place the pinned binary there or run online once."
        )

    dest = config.engines_dir() / spec["asset"]
    if fetch is None:
        fetch = _default_fetch
    fetch(spec["url"], dest)
    got = _sha256(dest)
    if got != expected:
        dest.unlink(missing_ok=True)
        raise EngineBinaryMismatch(
            f"Downloaded Vina from {spec['url']} but sha256 {got[:12]}… != pinned "
            f"{expected[:12]}…. Deleted it; refusing to run an unverified binary."
        )
    _make_executable(dest)
    return dest, version


def _make_executable(path: Path) -> None:
    if not path.name.endswith(".exe"):
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _default_fetch(url: str, dest: Path) -> None:
    # ~4 MB binary; honour the §4 disk floor before writing.
    config.require_free_space(64 * 1024**2, dest.parent)
    import httpx

    dest.parent.mkdir(parents=True, exist_ok=True)
    with httpx.stream("GET", url, follow_redirects=True, timeout=120) as r:
        r.raise_for_status()
        tmp = dest.with_suffix(dest.suffix + ".part")
        with tmp.open("wb") as fh:
            for chunk in r.iter_bytes(1 << 20):
                fh.write(chunk)
        tmp.replace(dest)

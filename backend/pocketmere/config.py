"""Runtime configuration and filesystem layout.

All paths derive from a single project *home*, resolved in this order:

1. ``POCKETMERE_HOME`` environment variable, if set.
2. ``E:\\pocketmere`` on Windows (the ASUS target, design doc §4).
3. ``~/.pocketmere`` on any other OS (cloud authoring / dev).

The SQLite store and any future caches live under ``<home>/data`` — never on
C: (design doc §4 disk rule). No path is hard-coded anywhere else in the code.

Disk free-space is read with :func:`shutil.disk_usage`, which on Windows calls
``GetDiskFreeSpaceEx`` — **not** WMI / ``Get-PSDrive`` (broken on the ASUS,
design doc §4). This satisfies the "check free space before any download, fail
loudly" rule without touching WMI.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from . import __version__


def project_home() -> Path:
    """Resolve the project home directory (not necessarily created yet)."""
    env = os.environ.get("POCKETMERE_HOME")
    if env:
        return Path(env).expanduser()
    if sys.platform.startswith("win"):
        return Path(r"E:\pocketmere")
    return Path.home() / ".pocketmere"


def data_dir() -> Path:
    """``<home>/data``, created on demand."""
    d = project_home() / "data"
    d.mkdir(parents=True, exist_ok=True)
    return d


def db_path() -> Path:
    """Path to the SQLite project store."""
    override = os.environ.get("POCKETMERE_DB")
    if override:
        p = Path(override).expanduser()
        p.parent.mkdir(parents=True, exist_ok=True)
        return p
    return data_dir() / "pocketmere.db"


@dataclass(frozen=True)
class DiskStatus:
    path: str
    total_bytes: int
    free_bytes: int

    @property
    def free_gb(self) -> float:
        return self.free_bytes / (1024**3)


def disk_status(path: Path | None = None) -> DiskStatus:
    """Free/total space for the filesystem holding ``path`` (default: data dir).

    Uses ``shutil.disk_usage`` (GetDiskFreeSpaceEx on Windows), never WMI.
    """
    target = path or data_dir()
    # disk_usage needs an existing directory; walk up until one exists.
    probe = target
    while not probe.exists():
        probe = probe.parent
    usage = shutil.disk_usage(str(probe))
    return DiskStatus(path=str(target), total_bytes=usage.total, free_bytes=usage.free)


class InsufficientDiskSpace(RuntimeError):
    """Raised when a planned download/write would not fit (fail loudly, §4)."""


# Fail-loud training/download floor (design doc §4; DR-0007; Alek's ruling: 3 GB).
MIN_TRAIN_FREE_BYTES = 3 * 1024**3


def require_training_space(path: Path | None = None) -> DiskStatus:
    """Refuse to train/download models unless >= 3 GB is free (fail loudly, §4)."""
    return require_free_space(MIN_TRAIN_FREE_BYTES, path)


def require_free_space(needed_bytes: int, path: Path | None = None) -> DiskStatus:
    """Assert at least ``needed_bytes`` are free, else raise loudly.

    Not exercised in M1 (nothing downloads), but wired and unit-tested so M2's
    model downloads honour the §4 rule from day one.
    """
    status = disk_status(path)
    if status.free_bytes < needed_bytes:
        raise InsufficientDiskSpace(
            f"Need {needed_bytes / 1024**3:.2f} GB free at {status.path} but only "
            f"{status.free_gb:.2f} GB available. Refusing to proceed (design doc §4)."
        )
    return status


def datasets_dir() -> Path:
    """Repo-level frozen reference data (``datasets/``), committed and versioned.

    Resolved relative to this package so an editable install from the repo finds
    it: ``<repo>/datasets``. Override with ``POCKETMERE_DATASETS``.
    """
    override = os.environ.get("POCKETMERE_DATASETS")
    if override:
        return Path(override).expanduser()
    return Path(__file__).resolve().parents[2] / "datasets"


def models_dir() -> Path:
    """Runtime model store (trained checkpoints), under the project data dir.

    Not committed (regenerable). On the ASUS this is ``E:\\pocketmere\\data\\models``.
    """
    d = data_dir() / "models"
    d.mkdir(parents=True, exist_ok=True)
    return d


def targets_cache_dir() -> Path:
    """Runtime target-library cache (fetched structures/ligands), under data dir.

    Not committed (regenerable from the sources). On the ASUS this is
    ``E:\\pocketmere\\data\\targets``. DR-0008/DR-0009.
    """
    d = data_dir() / "targets"
    d.mkdir(parents=True, exist_ok=True)
    return d


def engines_dir() -> Path:
    """Where fetched engine binaries live (the AutoDock Vina executable).

    Not committed (platform-specific, verified by sha256). On the ASUS this is
    ``E:\\pocketmere\\data\\engines``. DR-0010.
    """
    d = data_dir() / "engines"
    d.mkdir(parents=True, exist_ok=True)
    return d


def docking_cache_dir() -> Path:
    """Runtime docking outputs (prepared PDBQT, poses), under the data dir.

    Not committed (regenerable). On the ASUS this is
    ``E:\\pocketmere\\data\\docking``. DR-0011.
    """
    d = data_dir() / "docking"
    d.mkdir(parents=True, exist_ok=True)
    return d


def code_version() -> str:
    """Short git commit if available, else the package version.

    Stored on every run row for reproducibility (design doc §5).
    """
    try:
        here = Path(__file__).resolve().parent
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(here),
            capture_output=True,
            text=True,
            timeout=3,
        )
        if out.returncode == 0 and out.stdout.strip():
            return f"{__version__}+git.{out.stdout.strip()}"
    except Exception:
        pass
    return __version__

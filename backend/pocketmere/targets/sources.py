"""Fetch-once-then-cache data sources for the target library (DR-0009).

ChEMBL (bioactivity/targets/ligands) on www.ebi.ac.uk, and RCSB PDB
(structures + entry metadata) on files.rcsb.org / data.rcsb.org — all free,
no key, $0. Every fetch is cached on disk and hashed; reads prefer the cache so
the app works offline after a one-time import. A cache miss while offline fails
loudly; nothing is ever invented.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import httpx

from .. import config

CHEMBL_BASE = "https://www.ebi.ac.uk/chembl/api/data"
RCSB_FILE = "https://files.rcsb.org/download"
RCSB_DATA = "https://data.rcsb.org/rest/v1/core/entry"

# Generic, non-identifying UA (privacy rule: never leak user identity to a host).
_UA = "Pocketmere/0.1 (local research app; +https://localhost)"
_TIMEOUT = 60.0


class OfflineCacheMiss(RuntimeError):
    """Needed a resource that is not cached, with fetching disabled/unavailable."""


@dataclass(frozen=True)
class Fetched:
    data: bytes
    from_cache: bool
    sha256: str
    url: str | None


def _sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _client() -> httpx.Client:
    return httpx.Client(headers={"User-Agent": _UA}, timeout=_TIMEOUT, follow_redirects=True)


def cached_get(
    url: str, cache_path: Path, *, offline: bool = False, client: httpx.Client | None = None
) -> Fetched:
    """Return bytes for ``url``, reading ``cache_path`` if present.

    Offline + not cached -> OfflineCacheMiss. A live fetch checks free disk
    (fail-loud, §4) before writing. The write is atomic (temp + replace).
    """
    if cache_path.exists():
        data = cache_path.read_bytes()
        return Fetched(data=data, from_cache=True, sha256=_sha256(data), url=None)
    if offline:
        raise OfflineCacheMiss(f"Not in cache and offline: {cache_path} ({url})")

    config.require_training_space()  # §4 / DR-0007: refuse if < 3 GB free
    owns = client is None
    cl = client or _client()
    try:
        resp = cl.get(url)
        resp.raise_for_status()
        data = resp.content
    finally:
        if owns:
            cl.close()

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache_path.with_suffix(cache_path.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(cache_path)
    return Fetched(data=data, from_cache=False, sha256=_sha256(data), url=url)


# --------------------------------------------------------------------------- #
# ChEMBL
# --------------------------------------------------------------------------- #

def chembl_target_search_url(query: str) -> str:
    from urllib.parse import quote
    return f"{CHEMBL_BASE}/target/search?q={quote(query)}&format=json"


def chembl_target_url(chembl_target_id: str) -> str:
    return f"{CHEMBL_BASE}/target/{chembl_target_id}?format=json"


def chembl_activities_url(chembl_target_id: str, limit: int = 100) -> str:
    # Standardised activities with a value; pChEMBL present = comparable potency.
    return (
        f"{CHEMBL_BASE}/activity?target_chembl_id={chembl_target_id}"
        f"&pchembl_value__isnull=false&limit={limit}&format=json"
    )


# --------------------------------------------------------------------------- #
# RCSB PDB
# --------------------------------------------------------------------------- #

def rcsb_structure_url(pdb_id: str, fmt: str = "cif") -> str:
    return f"{RCSB_FILE}/{pdb_id.upper()}.{fmt}"


def rcsb_entry_url(pdb_id: str) -> str:
    return f"{RCSB_DATA}/{pdb_id.upper()}"


def rcsb_chemcomp_url(code: str) -> str:
    """Chemical-component (ligand) record — carries the canonical SMILES."""
    return f"https://data.rcsb.org/rest/v1/core/chemcomp/{code.upper()}"

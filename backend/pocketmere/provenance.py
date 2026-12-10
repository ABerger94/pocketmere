"""Provenance primitives.

Every import and every produced number must be traceable to its exact input
(design doc §5: "Every prediction row stores: model + version, input hash,
parameters, timestamp, ..."). This module provides the hashing used as the
stable fingerprint of an input.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def input_hash(kind: str, value: str) -> str:
    """Stable hash of a raw import (kind + verbatim value).

    Hashes the *raw* user input, not the canonical form, so two different ways
    of writing the same molecule remain distinguishable in the audit trail even
    though they dedupe to one stored structure by InChIKey.
    """
    payload = json.dumps({"kind": kind, "value": value}, sort_keys=True, separators=(",", ":"))
    return sha256_hex(payload)


def params_hash(params: dict[str, Any]) -> str:
    """Stable hash of a parameter dict (for reproducibility of runs)."""
    payload = json.dumps(params, sort_keys=True, separators=(",", ":"), default=str)
    return sha256_hex(payload)

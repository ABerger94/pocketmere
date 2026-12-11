"""Generator interface + shared value objects (M6, DR-0013)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

# Hard caps (design §4 CPU budgets; DR-0013 decision 2).
MAX_COUNT = 100
DEFAULT_COUNT = 24
MAX_TIME_BUDGET_S = 120.0
DEFAULT_TIME_BUDGET_S = 30.0
MAX_SEED_SMILES_CHARS = 2000


class GeneratorUnavailable(RuntimeError):
    """The generator's external dependency is not installed/configured.

    An environment problem, surfaced as HTTP 503 (the Vina pattern,
    DR-0010) — never papered over with substitute output.
    """


class InvalidSeed(ValueError):
    """The seed molecule cannot be parsed or is out of bounds (HTTP 422)."""


@dataclass(frozen=True)
class GenerationParams:
    count: int = DEFAULT_COUNT
    seed: int = 42
    time_budget_s: float = DEFAULT_TIME_BUDGET_S

    def clamped(self) -> "GenerationParams":
        return GenerationParams(
            count=max(1, min(int(self.count), MAX_COUNT)),
            seed=int(self.seed),
            time_budget_s=max(0.1, min(float(self.time_budget_s), MAX_TIME_BUDGET_S)),
        )

    def as_dict(self) -> dict[str, Any]:
        return {"count": self.count, "seed": self.seed,
                "time_budget_s": self.time_budget_s}


@dataclass
class GeneratedCandidate:
    smiles: str                      # canonical SMILES (validated)
    transformation: str              # named edit / method note
    parent_smiles: str               # seed molecule it derives from
    similarity_to_seed: float | None = None  # Morgan Tanimoto, descriptive only


@dataclass
class GenerationResult:
    status: str  # 'ok' | 'partial_budget' | 'empty' | 'error'
    candidates: list[GeneratedCandidate] = field(default_factory=list)
    detail: str | None = None
    rejected: dict[str, int] = field(default_factory=dict)  # reason -> count
    elapsed_s: float = 0.0
    pool_size: int | None = None     # enumerated pool before selection, if known


class Generator(Protocol):
    """What every generator (Tier L enumerator, Tier P REINVENT4) provides."""

    name: str
    version: str
    tier: str  # 'L' | 'P'
    method_label: str  # honest human-readable method name for UI/report

    def availability(self) -> dict[str, Any]:
        """{'available': bool, 'reason': str|None, ...} — probed, never assumed."""
        ...

    def generate(self, seed_smiles: str, params: GenerationParams) -> GenerationResult:
        """Generate candidates from a seed. Raises InvalidSeed /
        GeneratorUnavailable; other failures return status='error'."""
        ...

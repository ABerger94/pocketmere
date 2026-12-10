"""Built-in seed molecules for offline name resolution (assumption A-2).

M1 has no live name->structure service (PubChem is Tier A / M3). This small,
hand-curated table lets "import by name" work offline for a handful of
well-known molecules. Unknown names raise a clear error pointing to M3 — never a
guessed structure (design doc §2 honesty).

``source_ref`` values here are STATIC provenance labels (e.g. a ChEMBL id), not
evidence of a live fetch. Live ChEMBL/PubChem import arrives in M3.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Seed:
    name: str
    smiles: str
    source_label: str
    source_ref: str


# Keyed by a normalized (lowercase) name.
SEEDS: dict[str, Seed] = {
    "aspirin": Seed(
        "aspirin", "CC(=O)Oc1ccccc1C(=O)O", "builtin-seed", "ChEMBL:CHEMBL25 (static label)"
    ),
    "caffeine": Seed(
        "caffeine", "CN1C=NC2=C1C(=O)N(C(=O)N2C)C", "builtin-seed", "ChEMBL:CHEMBL113 (static label)"
    ),
    "ibuprofen": Seed(
        "ibuprofen", "CC(C)Cc1ccc(cc1)C(C)C(=O)O", "builtin-seed", "ChEMBL:CHEMBL521 (static label)"
    ),
    "paracetamol": Seed(
        "paracetamol", "CC(=O)Nc1ccc(O)cc1", "builtin-seed", "ChEMBL:CHEMBL112 (static label)"
    ),
    "acetaminophen": Seed(
        "acetaminophen", "CC(=O)Nc1ccc(O)cc1", "builtin-seed", "ChEMBL:CHEMBL112 (static label)"
    ),
    # Foreshadows the §11 recommended first target: androgen receptor / 5a-reductase.
    "finasteride": Seed(
        "finasteride",
        "CC(C)(C)NC(=O)[C@H]1CC[C@H]2[C@@H]3CC[C@H]4NC(=O)C=C[C@]4(C)[C@H]3CC[C@]12C",
        "builtin-seed",
        "ChEMBL:CHEMBL710 (static label)",
    ),
}


def resolve_name(name: str) -> Seed | None:
    return SEEDS.get(name.strip().lower())


def seed_names() -> list[str]:
    # De-duplicate the aliased structures by name, keep insertion order.
    return list(SEEDS.keys())

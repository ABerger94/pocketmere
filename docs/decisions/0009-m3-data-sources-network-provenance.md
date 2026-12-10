# DR-0009 — M3 data sources, network hosts, fetch/cache/provenance, parser

**Date:** 2026-12-10
**Status:** Proposed (docs-first; code on Alek's sign-off)
**Context milestone:** M3
**Decider:** Claude, per design doc §6 (free Tier-A sources), §4 (offline cache,
$0, fail-loud disk), §2 (provenance, nothing invented).

## Sources (all free, Tier A)

| Need | Source | Host | Access |
|---|---|---|---|
| Target record + known ligands/bioactivity | ChEMBL REST | `www.ebi.ac.uk` | **already allowed** (verified: `GET /chembl/api/data/target/search` → 200) |
| Experimental structure file (mmCIF/PDB) | RCSB PDB | `files.rcsb.org` | **needs allowlist** (M3 step 0) |
| Structure + co-crystal ligand metadata | RCSB Data API | `data.rcsb.org` | **needs allowlist** (M3 step 0) |
| Structure fallback (no experimental model) | AlphaFold DB | `alphafold.ebi.ac.uk` | needs allowlist **only if used** (deferred) |
| Accession/sequence mapping (if needed) | UniProt REST | `rest.uniprot.org` | needs allowlist **only if needed** (ChEMBL target records already carry the UniProt accession, so likely not required for M3) |

ChEMBL is confirmed reachable on the already-approved host, so the core import
path (target + ligands) works today. Only the **structure** path needs new hosts,
requested up front in M3 step 0 with these exact names — the same approval
pattern Alek used for `dataverse.harvard.edu` (M2-1) and `download.pytorch.org`
(M2-4). No paid API, no key, no account ($0 rule).

### Concrete endpoints (for reference)

- ChEMBL target search: `…/chembl/api/data/target/search?q=<query>&format=json`
- ChEMBL activities: `…/chembl/api/data/activity?target_chembl_id=<id>&format=json`
- ChEMBL molecule: `…/chembl/api/data/molecule/<id>?format=json`
- RCSB structure file: `https://files.rcsb.org/download/<PDBID>.cif`
- RCSB entry metadata: `https://data.rcsb.org/rest/v1/core/entry/<PDBID>`

## Fetch / cache / provenance policy

- **Fetch once, then cache** under `data/targets/<id>/` (DR-0008). Every fetch
  records: URL, HTTP status, retrieval timestamp, bytes, and `sha256` of the body
  → a `provenance_records` row + the `import.json` manifest.
- **Offline after import.** Reads come from cache; the app is usable with the
  network off (design §4). An offline cache miss fails loudly, never invents.
- **Fail-loud disk.** Before writing a fetched file, call
  `config.require_training_space()` (the 3 GB floor, §4 / DR-0007) — reused, not
  re-invented. Structure files are small (MB), but the rule holds uniformly.
- **Nothing invented.** If a structure or ligand is unavailable, that is reported
  as "not found", never substituted. Bioactivity numbers are stored with their
  unit, type, and assay id — no unlabelled numbers (§2).
- **HTTP client:** reuse `httpx==0.29.0` (already a base dependency); a polite
  `User-Agent` that names the app generically (no personal data, per the privacy
  rule) and respects each API's rate guidance (fetch sequentially, small target).

## Structure parser dependency

**Decision: `gemmi==0.7.5`** (new optional extra `targets = ["gemmi==0.7.5"]`).

- Verified Windows wheel: `gemmi-0.7.5-cp313-cp313-win_amd64.whl` (no compiler on
  the ASUS). Also Linux cp313 for the cloud.
- Why gemmi: mmCIF-native (RCSB serves mmCIF; RDKit's mmCIF support is weak),
  fast, tiny, reads coordinates directly — all M3 needs server-side is to pull a
  **co-crystal ligand's atom coordinates** to compute a pocket bounding box.
  Structure *rendering* is done client-side by Mol* from the cached file, so no
  heavyweight server parser is required.
- Alternative considered: `biopython==1.88` (wheel also confirmed) — heavier,
  PDB-centric; kept as a fallback, not the default. RDKit-only rejected (mmCIF).

Only the `targets` extra pulls gemmi; M1/M2 installs stay unchanged. Exact
transitive pins frozen into `backend/requirements-targets.lock.txt` after a
verified install at M3 step 0 (the DR-0006 pattern).

## Open items this creates

- **B-4 (opens at M3 step 0):** allowlist `files.rcsb.org` + `data.rcsb.org`
  (Alek approval). Without them the ChEMBL half imports but structures cannot be
  fetched; the offline-from-cache exit needs a one-time successful fetch.
- UniProt / AlphaFold hosts requested later only if a chosen target needs them.

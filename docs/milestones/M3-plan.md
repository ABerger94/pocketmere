# M3 — Target library — Milestone Plan

**Date opened:** 2026-12-10
**Branch:** `claude/fervent-darwin-gtzrs9` (campaign branch; M2 merged as PR #2).
**Design doc:** §5.3 (target library), §6 (data sources), §4 (offline-from-cache,
$0, E: drive), §2 (honesty), §8 (redocking sets up M4).
**Status:** docs-first. **Code starts only on Alek's sign-off of this plan.**

## Goal

Search public sources for a disease-relevant protein target, import it with its
structure(s), its known ligands, and a selected binding pocket — every item
provenance-stamped and cached so the app works offline afterward. This is the
foundation M4 (docking) and M5 (ranking) build on.

## Exit gate (design doc §9)

> ChEMBL/PDB import, caching, pocket selection.
> *Exit:* one real target imported end-to-end with provenance; works offline from cache.

Concretely, M3 is done when:

1. A real target (see open question 1) is imported end-to-end: its ChEMBL target
   record, at least one experimental structure (RCSB PDB), and its known ligands
   with bioactivity — each row carrying source, source ID, retrieval timestamp,
   and a content hash (provenance-first, §2/§5).
2. A binding **pocket** is selected on the structure and stored (residue set
   and/or box center+size), with provenance, ready for M4 docking.
3. After the one-time fetch, the whole target (structure, ligands, pocket)
   **loads and renders from the local cache with the network off** — proven, not
   asserted.
4. Nothing is invented: no guessed structures, no unlabelled bioactivity numbers;
   imports only *propose* data (unreviewed) per the Vitalis governance rule (§5).
5. Runs within §4 budgets: fetch checks free space and fails loudly (<3 GB);
   cache lives under `E:\pocketmere\data`; install + offline run verified on the
   ASUS (Alek witness, as in M1/M2).

## Approach (decision records)

- **DR-0008** — target-library data model + offline cache layout (new SQLite
  tables `targets`, `target_structures`, `target_ligands`, `pockets`; schema
  migration from v1; raw files cached on disk; provenance reuses the existing
  `provenance_records` table).
- **DR-0009** — data sources, network hosts, fetch/cache/provenance policy, and
  the structure-parser dependency choice.

## Work breakdown (each step: tests green, buildout log updated)

0. **Network/dep pre-flight (FIRST).** Confirm ChEMBL (`www.ebi.ac.uk`, already
   allowed) reachable; request allowlist for the structure/metadata hosts
   (`files.rcsb.org`, `data.rcsb.org`, and `rest.uniprot.org` / `alphafold.ebi.ac.uk`
   if used — Alek approves each, as with M2's dataverse). Verify one real PDB
   fetch + one ChEMBL target query succeed. Pin the structure parser and confirm
   its Windows cp313 wheel (DR-0009).
1. **Store + cache (M3-1).** Schema migration (v1→v2) adding the four tables;
   on-disk cache dir layout; offline read path; provenance on every import.
2. **Fetchers (M3-2).** ChEMBL target + known ligands (bioactivity, labelled);
   RCSB structure file + co-crystal ligand metadata. Fetch-once → cache + hash +
   provenance. Offline mode serves from cache; a cache miss with no network fails
   loudly, never silently invents.
3. **Pocket selection (M3-3).** Backend pocket representation; auto-derive a box
   from a co-crystal ligand (reproducible) + manual residue selection in Mol*.
4. **API + UI (M3-4).** Target search/import/view endpoints; a target panel that
   renders the structure in Mol*, lists known ligands, and shows/edits the pocket.
   Import the first target end-to-end; prove offline-from-cache; screenshots;
   exit report; ASUS handoff update.

## Open questions for Alek (before/at code)

1. **First validation target + structure.** Design recommends the androgen-receptor
   / 5α-reductase axis (pairs with Vitalis; finasteride-class ligands for M4
   redocking and M5 known-actives). My recommendation: **5α-reductase 2 (SRD5A2),
   PDB `7BW1`** — it has finasteride co-crystallized, which directly seeds M4
   redocking. Alternative: **androgen receptor LBD, PDB `2AM9`** (testosterone).
   Pick one, or name another.
2. **Structure source priority.** PDB (experimental) first, **AlphaFold DB** only
   as a fallback for targets lacking an experimental structure? (Recommended.)
3. **Pocket for M3.** Auto box from the co-crystal ligand *plus* manual Mol*
   residue selection/override? (Recommended — auto is reproducible, manual covers
   apo structures.)
4. **Governance surface.** Imports land as **unreviewed** (AI only proposes;
   §5). Confirm M3 just needs the unreviewed state visible, with human review
   deferred to a later pass (not blocking M3 exit).

## Out of scope for M3 (named, not assumed)

- Docking / poses / scores (M4).
- Ranking / shortlist / reports (M5).
- Generation (M6).
- Full ChEMBL mirroring — M3 fetches only the chosen target's records, cached.
- Biological review workflow UI (governance state is recorded; review UI later).

## Risks (surfaced, §10)

- **R-1:** RCSB / UniProt / AlphaFold hosts need allowlisting (Alek approval), as
  dataverse/pytorch did in M2. Mitigation: pre-flight step 0 requests them up
  front with the exact hostnames.
- **R-2:** mmCIF/PDB parsing dependency must have a Windows cp313 wheel (no
  compiler on the ASUS). Mitigation: DR-0009 picks a wheel-shipping parser and
  verifies via `pip download` before use (the A-7 pattern).
- **R-3:** Pocket selection UX in Mol* on the integrated GPU. Mitigation: the
  auto-box-from-ligand path needs no WebGL interaction; manual selection is a
  progressive enhancement.
- **R-4:** Offline proof must be real. Mitigation: exit step cuts network and
  re-renders the target from cache (like M2's frozen-split discipline).

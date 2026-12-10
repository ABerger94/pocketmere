# M3 — Target library — exit report

**Milestone:** M3 (Target library) — ChEMBL/PDB import, caching, pocket selection.
**Exit gate (design doc §9):** *one real target imported end-to-end with
provenance; works offline from cache.*
**Status:** criteria 1–4 **met and proven in the cloud**; criterion 5's
ASUS-witness portion is **pending Alek** (the install + offline run on the
i7-4700HQ), exactly as M1/M2 were witnessed. Nothing is pushed — held for Alek's
word per the standing rule.

---

## The target

Chosen per M3-plan open question 1 (recommended default, androgen / 5α-reductase
axis — pairs with Vitalis, finasteride-class ligands):

- **ChEMBL target:** `CHEMBL1856` — *3-oxo-5-alpha-steroid 4-dehydrogenase 2*
  (5α-reductase 2), *Homo sapiens*, SINGLE PROTEIN, **UniProt P31213**.
- **Structure:** **PDB 7BW1** — *Crystal structure of Steroid 5-alpha-reductase 2
  in complex with Finasteride*, X-RAY DIFFRACTION, **2.8 Å**.
- **Co-crystal ligand:** `NDX` (covalent NADP–dihydrofinasteride adduct, 75
  atoms) — kept honestly as a large adduct, not trimmed to look like a clean
  finasteride box (see DR-0009 note).

## Exit criteria

| # | Criterion | State | Evidence |
|---|-----------|-------|----------|
| 1 | Real target imported end-to-end with provenance (ChEMBL record + ≥1 RCSB structure + known ligands; each row carries source, source ID, timestamp, content hash) | **Met** | Live proof below; `provenance_records` row per fetch with URL + sha256 + from_cache |
| 2 | Binding pocket selected on the structure and stored (box/residues) with provenance, ready for M4 | **Met** | Pocket `ligand_box` derived_from `cocrystal:NDX`, center/size stored |
| 3 | After one-time fetch, whole target loads/renders from local cache **with network off** — proven, not asserted | **Met** | Offline proof below: network sabotaged, full rebuild from cache, `from_cache=True`, zero network calls |
| 4 | Nothing invented: no guessed structures, no unlabelled bioactivity; imports only *propose* (unreviewed) per §5 governance | **Met** | `review_state='unreviewed'` on import; activity shown with measured type+unit; import 502s rather than fabricating when a source is down |
| 5 | Within §4 budgets (fail-loud <3 GB disk guard; cache under `E:\pocketmere\data`); **install + offline run verified on the ASUS (Alek witness)** | **Partial** | Disk guard + cache-dir done & tested in cloud; **ASUS witness pending Alek** (see `asus-handoff.md` → M3) |

## Exit-gate proof (captured in the cloud, 2026-12-10)

Script: a fresh temp DB, a live import, then a **second** fresh DB rebuilt with
`sources._client` monkey-patched to **raise on any network use**.

**Step 1 — live end-to-end import (ChEMBL + RCSB):**

```
[LIVE] target #1: 3-oxo-5-alpha-steroid 4-dehydrogenase 2  (Homo sapiens, CHEMBL1856, UniProt P31213)
  structure PDB:7BW1 fmt=mmcif method=X-RAY DIFFRACTION res=2.8 cached=True
    sha256=141959f7767cb74454cf5c743be985bf8f598ded7c15d35149160be70f8fccb8
  ligands: 26 (co-crystal first)
    co-crystal NDX: (no activity)
    CHEMBL25081: Ki 260.0 nM
    CHEMBL710: IC50 1.2 nM
  pocket kind=ligand_box derived_from=cocrystal:NDX
    center=[-29.547, 15.111, 37.139] size=[29.505, 20.607, 24.387]
```

**Step 2 — offline rebuild, network SABOTAGED:**

```
[OFFLINE] target #1: 3-oxo-5-alpha-steroid 4-dehydrogenase 2  (Homo sapiens, CHEMBL1856, UniProt P31213)
  structure PDB:7BW1 fmt=mmcif method=X-RAY DIFFRACTION res=2.8 cached=True
    sha256=141959f7767cb74454cf5c743be985bf8f598ded7c15d35149160be70f8fccb8
  ligands: 26 (co-crystal first)
  pocket kind=ligand_box derived_from=cocrystal:NDX
    center=[-29.547, 15.111, 37.139] size=[29.505, 20.607, 24.387]

RESULT: offline rebuild PASSED — structure(s) served from cache, ligands + pocket reconstructed, zero network calls.
```

The sha256 and the pocket box are byte-identical live vs. offline; the offline
run completed with the network call path wired to throw. This is the exit gate's
"proven, not asserted" clause.

## What shipped

- **Store (M3-1):** schema v1→v2 migration; `targets`, `target_structures`,
  `target_ligands`, `pockets`; on-disk cache under `data/targets/<id>/`;
  offline-first read path; provenance on every import.
- **Fetchers (M3-2):** ChEMBL target record + known ligands (bioactivity,
  labelled); RCSB mmCIF + co-crystal ligand; fetch-once → atomic write + sha256 +
  provenance; `gemmi==0.7.5` for coordinates; generic non-identifying User-Agent.
- **Pocket (M3-3):** auto box from the co-crystal ligand (4 Å padding);
  manual box/residue pocket via `POST /api/targets/{id}/pockets`.
- **API + UI (M3-4):** `GET /api/targets`, `POST /api/targets/import` (502 on
  source failure), `GET /api/targets/{id}`, `GET /api/targets/{id}/structure/{sid}`
  (404 on cache miss), `POST /api/targets/{id}/pockets`. Frontend **Targets** tab:
  import form, target list, detail with Mol* structure, ligands table, and the
  pocket box with its provenance.

## Tests & build

- **Backend:** `65 passed` (`pytest`), incl. `test_target_store.py` (6),
  `test_targets.py` (8), `test_target_api.py` (5).
- **Frontend:** `tsc --noEmit` + `vite build` green.

## Commits (branch `claude/fervent-darwin-gtzrs9`, local — unpushed)

- `64910c7` M3-1 store (schema v2) + cache dir + targets extra
- `ac42715` M3-2 fetchers + structure parsing + offline import orchestration
- `d474983` M3-3/M3-4 backend: target API endpoints + pocket request models
- `818ac7b` M3-4 frontend: Targets tab (import, structure, ligands, pocket)

## Open / carried forward

- **Criterion 5 ASUS witness** — Alek runs the M3 section of `asus-handoff.md`
  (import CHEMBL1856/7BW1, then confirm it reloads offline). Until then M3 is
  "cloud-proven, ASUS-pending", the same standing as M1/M2 before their witness.
- **Push + PR #3** — still held; awaiting Alek's explicit "push".

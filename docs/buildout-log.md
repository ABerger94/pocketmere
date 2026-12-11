# Pocketmere — Buildout Log

Chronological record of what was built, in what order, with what evidence.
Updated per logical step (design doc §10).

---

## 2026-12-10 — M1 kickoff

**Environment established (measured).** Authoring in a Claude Code **Linux cloud
container**, not the ASUS (DR-0001). Python 3.13.18, Node 22.23.5, 60 GB free,
~15 GB RAM. Repo on branch `claude/fervent-darwin-gtzrs9`, remote
`ABerger94/pocketmere` (no push without Alek's word).

**§4 pre-build install verification (done before writing code).**
- Created `./.venv`, installed RDKit + FastAPI stack.
- `import rdkit` → **2026.09.3**. Descriptors, ETKDGv3 3D embed, and 2D SVG all
  verified for aspirin + caffeine.
- Confirmed `cp313 win_amd64` wheels exist for every compiled dep (rdkit, numpy,
  pydantic_core) → ASUS install needs no compiler (DR-0003).

**Commit 1 — docs-first (this commit).**
- `docs/design-doc.md` — authoritative spec committed into the repo.
- `docs/milestones/M1-plan.md` — concrete exit gate + work breakdown.
- `docs/decisions/0001..0004` — authoring-vs-ASUS witness, FastAPI, dep pins,
  SQLite store.
- `docs/assumptions-and-blockers.md` — B-1 (ASUS witness) + A-1..A-5.
- `docs/buildout-log.md` — this file.
- *No application code in this commit* (docs-first rule, §10).

**Commit 2 — backend (store + RDKit service + FastAPI).**
- `pyproject.toml` — editable install (`pip install -e .`), `pocketmere` CLI,
  pins from DR-0003, package under `backend/pocketmere`.
- `config.py` — project-home/path resolution, `shutil.disk_usage` free-space
  check (no WMI), `code_version()` (git short hash) for run reproducibility.
- `provenance.py` — sha256 input/param hashing.
- `disclaimers.py` — verbatim §2 non-claims + sentence-scoped language-rule checker.
- `seeds.py` — offline name→SMILES seed table (A-2), static ChEMBL labels.
- `chem.py` — RDKit parse (SMILES/name/molblock), labelled descriptor panel,
  Lipinski/Veber flags, 2D SVG, ETKDGv3 3D MOL block (seeded).
- `store.py` — SQLite schema (molecules/runs/predictions/provenance + meta),
  InChIKey dedupe, provenance trail.
- `service.py` — parse→descriptors→persist orchestration (HTTP-free).
- `models.py` — pydantic schemas (labels structurally required).
- `app.py` — FastAPI: health, disclaimer, seeds, molecules CRUD, /svg, /mol3d;
  serves built frontend if present; binds localhost in `cli.py`.
- `backend/requirements.lock.txt` — transitive lock (uvloop marked POSIX-only).

**Evidence (cloud):**
- `pocketmere doctor` → RESULT OK; aspirin MW 180.159 g/mol.
- `pytest` → **28 passed** (golden descriptors for aspirin+caffeine, chem,
  store/service dedupe + provenance, full API, language rule).

**Two bugs found and fixed by the tests before commit:**
1. Shared SQLite connection across FastAPI's threadpool → `check_same_thread=False`.
2. Language checker split multi-word negation cues into tokens ("is"/"a"),
   wrongly negating everything → rewrote as sentence-scoped negation.

**Commit 3 — frontend (React/Tailwind/Vite/TS + Mol* + 2D panel).**
- Vite 6 + React 18 + TypeScript (strict) + Tailwind 3.4, mobile-first.
- Components: `MoleculeImport` (SMILES/name/MOL block + seed chips),
  `Structure2D` (RDKit SVG via `/svg`), `MolstarViewer` (Mol* 5.13.1, loads the
  `/mol3d` MOL block; degrades gracefully if WebGL is absent),
  `DescriptorPanel` (every value shows model+version+unit; Lipinski/Veber as
  individual checks), `Disclaimer` (verbatim §2 banner), `App` shell + library.
- Dev proxies `/api` to uvicorn; prod is served by FastAPI from `frontend/dist`.
- Pinned Mol* after checking the registry (my first guess, 4.19, didn't exist;
  real latest is 5.13.1). Fixed the Vite-template TS6310 by dropping project
  references for a single type-check-only tsconfig.

**Evidence (cloud):**
- `npm run build` → `tsc --noEmit` clean, `vite build` OK (1619 modules; Mol*
  scss skin compiled via sass).
- Served the built app from `pocketmere serve`; curl confirmed `/` (HTML),
  `/api/health`, import aspirin (InChIKey BSYNRYMUTXBXSQ-UHFFFAOYSA-N) + caffeine,
  `/svg`, `/mol3d`, and 422 on an unknown name.
- Headless Chromium (Playwright) drove the UI: **Mol* rendered a real WebGL
  canvas (596×636) for both molecules.** Screenshots in `docs/evidence/`:
  `m1-aspirin-desktop.png`, `m1-caffeine-desktop.png`, `m1-aspirin-mobile.png`.

**Commit 4 — M1 close-out (docs).**
- `docs/asus-handoff.md` — runbook for Alek to close B-1 on the ASUS.
- `docs/milestones/M1-exit-report.md` — criterion-by-criterion exit status,
  evidence index, honesty enforcement, and what M2 needs from Alek.
- Updated assumptions/blockers (B-1 de-risk note) and this log.

**M1 status: functionally complete and verified in the cloud (28 pytest green,
build green, 2D+3D screenshots). One open item: B-1 (ASUS install witness) —
handed off to Alek. Nothing pushed; no PR; nothing merged.**

---

## 2026-12-10 — M1 merged; M2 kickoff (docs-first)

**M1 closed.** Alek ran the ASUS handoff, confirmed M1 works on the laptop, and
merged PR #1 to `main` (merge commit `b876441`). **B-1 resolved** — the full M1
exit gate is met. Local `main` + campaign branch restarted from the merged base.

**M2 pre-flight (§4 verify-before-build).** Measured in the cloud venv:
- torch 2.15.0 — cp313 win_amd64 wheel (126.7 MB; PyPI Windows torch = CPU build).
- chemprop 2.3.1 — pure-python; `Requires-Python <3.15,>=3.11`; **rdkit/numpy
  UNPINNED** → compatible with M1's RDKit 2026.9.3 / numpy 2.5.5. `torch>=2.1`.
- scikit-learn 1.10.0 — cp313 win_amd64 wheel.
- **PyTDC 1.1.15 — INCOMPATIBLE:** pins `rdkit<2024.3.1` + `numpy<2.0.0` (would
  break the ASUS-witnessed M1 install) and drags cellxgene-census / tiledbsoma /
  transformers. An isolated probe install failed (sklearn source-compile on 3.13).
  Decision (DR-0006): **no PyTDC dependency**; TDC data is fetched once in an
  isolated env and vendored as frozen, hashed CSVs.

**Commit (M2 docs-first).** M2 plan + DR-0005 (pluggable predictor interface,
Chemprop-first + DeepChem + sklearn baseline), DR-0006 (ML pins + PyTDC
quarantine), DR-0007 (frozen TDC splits, ensemble uncertainty, disk/CPU budgets).
Ledger updated: B-1 resolved, B-2 (TDC acquisition) + A-6/A-7 added. *No M2 code.*

_Next: Alek signs off the M2 plan + confirms the 3 open questions (disk ceiling,
ensemble N, baseline-only fallback), then M2 build starts with the step-0 CPU
smoke test._

## 2026-12-10 — M2-1 / M2-2

**M2-1 (committed `56e2a88`).** Froze the 4 TDC ADMET datasets via an isolated
Python 3.11 env (`tools/acquire_tdc.py`, PyTDC 0.4.1) → `datasets/tdc/` (1.3 MB,
hashed `split.json`, official test splits). Required allowing
`dataverse.harvard.edu` on the Cloud1 environment (Alek approved). A-7 + B-2 resolved.

**M2-2 (this commit) — predictor interface + torch-free baseline backend.**
- `ml/base.py` (PropertyPredictor, Prediction, 4 EndpointSpecs, split_hash),
  `ml/datasets.py` (frozen loader + hard test-split guard, §8),
  `ml/features.py` (Morgan ECFP4/2048 via rdFingerprintGenerator),
  `ml/baseline.py` (RF on fingerprints; tree-variance uncertainty; max-Tanimoto
  applicability domain), `ml/evaluate.py` (metrics on frozen test),
  `ml/registry.py` (lazy single-resident backend).
- CLI: `pocketmere train-admet`, `pocketmere eval-admet`. Extras split:
  `ml` = sklearn+joblib (torch-free baseline), `chemprop` = torch+chemprop (M2-4).
- **Baseline metrics on frozen held-out TDC test splits (honest):**
  solubility MAE 1.378 / RMSE 1.753 / R² 0.416;
  caco2 MAE 0.422 / RMSE 0.524 / R² 0.418;
  herg ROC-AUC 0.778 / PR-AUC 0.882; ames ROC-AUC 0.838 / PR-AUC 0.885.
- Trained all 4 on this CPU in ~1 min (the ASUS i7-4700HQ will be slower).
- pytest: **38 passed** (28 M1 + 10 ML). Every prediction carries
  model+version+training-split+uncertainty+applicability.

_Next: M2-3 (persist ADMET + API + UI property panel), then M2-4 (Chemprop + report)._

## 2026-12-10 — M2-3 (persist ADMET + API + UI property panel)

- store: `predictions_for_molecule` (join predictions↔runs).
- service: `compute_admet` (lazy ML import; adds an `admet` run + labelled
  prediction rows; returns rich items). `Prediction.to_rich()` adds label/task/
  applicability for the API.
- API: `GET /api/admet/backends`, `POST/GET /api/molecules/{id}/admet`.
- UI: `PropertyPanel` — per-endpoint value ± uncertainty, model, training-split
  hash, applicability badge (out-of-domain greyed), "model estimates not measured"
  note; wired below the descriptor panel. Mobile-first.
- pytest: **41 passed** (+3 ADMET API). Frontend `tsc`+`vite build` green.
- Evidence: `docs/evidence/m2-aspirin-desktop.png`, `m2-caffeine-mobile.png`
  (ADMET panel live: aspirin Ames 0.07 in-domain, hERG 0.69 near-domain flagged).

_Next: M2-4 — Chemprop backend behind the interface + baseline-vs-Chemprop
validation report (frozen splits); ASUS CPU timing is Alek's witness._

## 2026-12-10 — M2-4 (Chemprop backend + validation report + M2 exit)

- `ml/chemprop_backend.py`: Chemprop 2.3.1 D-MPNN, 5-member ensemble (N=5),
  ensemble mean = value, ensemble std = uncertainty ("ensemble_std"); regression
  targets standardized on train only, unscaled at output; Tanimoto applicability
  domain identical to baseline; torch imported lazily (torch-free paths unaffected).
- registry: "chemprop" registered; CLI `train-admet --backend chemprop` wired.
- Frontend: PropertyPanel backend selector (Chemprop first, baseline fallback) +
  `admetBackends()` API/types. tsc + vite build green.
- Disk guard wired: `config.require_training_space()` (3 GB, Alek's ruling) now
  called at the start of both backends' `train_endpoint` (fail-loud, §4/DR-0007),
  with a test.
- Deps (honest correction): chemprop → cuik_molmaker_pin==2026.9.2 hard-pins
  rdkit==2026.09.2; base pin unified to 2026.9.2 (41 M1/ML tests unchanged, incl.
  golden descriptors). `backend/requirements-ml.lock.txt` frozen. DR-0003/0006 +
  A-6 corrected. ASUS cp313 wheels confirmed (rdkit 2026.9.2, torch 2.15.0, chemprop).
- **Validation (frozen held-out TDC test, both backends, no tuning on test):**
  solubility R² 0.42→**0.78**; caco2 R² 0.42→**0.19**; hERG ROC-AUC 0.78→**0.70**;
  ames ROC-AUC 0.84→**0.85**. Chemprop wins on the two large sets, loses on the
  two small — reported as measured. Both backends ship; choice is per-endpoint.
  Full table: `docs/milestones/M2-validation-report.md`.
- pytest: **46 passed** (Chemprop test auto-skips without torch). Cloud CPU train
  times recorded (hERG ~2m, Caco-2 ~8m, Ames ~11m, solubility ~18m).
- Pushed to branch; **PR #2** opened against `main` (Alek's explicit word). Not
  merged. Open: **B-3** — ASUS install + Chemprop CPU timing (Alek witness;
  baseline-only fallback accepted). M2 exit report: `docs/milestones/M2-exit-report.md`.

## 2026-12-10 — M2 witnessed (B-3 closed) + M3 docs-first opened

- **M2 witnessed on the ASUS** by Alek ("it works on my laptop"): the ADMET
  property panel installs and runs on the i7-4700HQ. **B-3 resolved**; M2 exit
  gate fully met (all 5 criteria). M2 impl merged as PR #2; validation/exit docs
  in PR #3.
- **M3 (Target library) opened, docs-first** (no code yet; awaiting Alek's
  sign-off of the plan + open questions):
  - `docs/milestones/M3-plan.md` — goal, exit gate (one real target imported
    end-to-end with provenance, works offline from cache), work breakdown,
    4 open questions (first target, structure-source priority, pocket UX,
    governance surface), risks.
  - `DR-0008` — target-library data model: new SQLite tables (targets,
    target_structures, target_ligands, pockets) via schema v1→v2 migration;
    on-disk cache layout under E:\pocketmere\data; provenance reuses the existing
    generic table; offline-first read path.
  - `DR-0009` — data sources + network + parser: ChEMBL on `www.ebi.ac.uk`
    (already allowed, verified 200); RCSB `files.rcsb.org`/`data.rcsb.org` need
    allowlisting (B-4, at M3 step 0); structure parser = `gemmi==0.7.5` (cp313
    win_amd64 wheel confirmed) in a new `targets` extra; httpx reused; fail-loud
    disk + provenance + nothing-invented policy.

## 2026-12-10 — M3 (Target library) code complete; cloud-proven, ASUS-pending

- **M3-1..M3-4 implemented.** Target library end-to-end: ChEMBL target + known
  ligands, RCSB structure + co-crystal ligand, auto/manual pocket, API, and a
  **Targets** tab in the UI (import form, target list, Mol* structure, ligands
  table, pocket box). Every row provenance-stamped (source, source ID, timestamp,
  sha256); imports land `unreviewed` (§5 governance).
- **Exit gate proven in the cloud** (`docs/milestones/M3-exit-report.md`):
  imported **CHEMBL1856** (5α-reductase 2, P31213) + **PDB 7BW1** (X-ray 2.8 Å,
  finasteride adduct) — 26 ligands incl. co-crystal `NDX`, pocket box center
  `[-29.547, 15.111, 37.139]` from `cocrystal:NDX`. Then **rebuilt from cache
  with the network monkey-patched to raise**: identical sha256 + pocket,
  `from_cache=True`, zero network calls. Criteria 1–4 met; criterion 5's ASUS
  witness is the one open item.
- **Honest note carried through:** 7BW1's bound species is `NDX`, a covalent
  NADP–dihydrofinasteride adduct (75 atoms → a large auto-box). Kept as-is, not
  trimmed to flatter the pocket (DR-0009).
- **Tests:** `65 passed` (test_target_store 6, test_targets 8, test_target_api 5).
  Frontend `tsc --noEmit` + `vite build` green.
- **Commits (local, unpushed):** `64910c7` M3-1, `ac42715` M3-2, `d474983`
  M3-3/M3-4 backend, `818ac7b` M3-4 frontend. **Not pushed** — held for Alek's
  explicit word. ASUS witness steps added to `asus-handoff.md` → M3.

## 2026-12-10 — M4 (Docking) opened, docs-first

- **M4 (Docking) plan + decision records written; no code yet** (awaiting Alek's
  sign-off of the plan + 3 open questions).
- **Pre-flight (verified live):** the `vina` PyPI binding has **no Windows and no
  cp313 wheel in any version** — unusable on the ASUS and in the cloud. Engine
  decision: **AutoDock Vina executable via subprocess** (Apache-2.0), pinned by
  release + sha256. Prep: **Meeko 0.8.0** (pure-python, installs everywhere) +
  RDKit; **no Open Babel** (GPL-2). Meeko is **LGPL-2.1** — recorded distribution
  flag (fine for personal use).
- **Honest benchmark note:** 5α-reductase 2 / finasteride (7BW1, `NDX`) is
  **covalent**, unusable as an RMSD redocking benchmark — excluded on the record.
  The redocking set is non-covalent drug-like complexes (Astex-Diverse-style),
  anchored with a clean androgen-receptor co-crystal to keep the first-target
  thread; frozen in the validation report before results (§8).
- Docs: `docs/milestones/M4-plan.md`; `DR-0010` (engine/prep/interface/licenses);
  `DR-0011` (data model v2→v3, reproducibility, redocking methodology +
  failure taxonomy). New blockers **B-5** (obtain Vina binary + host allowlist,
  resolves at M4 step 0) and **B-6** (Meeko LGPL, informational); assumptions
  **A-8**/**A-9**.

## 2026-12-10 — M4-0 pre-flight done (B-5 resolved)

- **Vina engine obtained + pinned.** No host allowlist needed — GitHub release
  assets pass the general proxy. Fetched and hashed both platform binaries of
  **AutoDock Vina 1.2.5**; ran the Linux one in the cloud (`vina --version` →
  *AutoDock Vina v1.2.5*). Windows `.exe` hash-verified (PE32+); its execution is
  the ASUS witness. Pins recorded in `backend/pocketmere/docking/engine_manifest.json`
  (linux `fa0126a2…`, win `b5a23b22…`). **B-5 resolved.**
- **Meeko 0.8.0** installs clean (pure-python wheel), does **not** disturb
  `rdkit==2026.9.2`, and exposes the prep APIs we need (MoleculePreparation,
  PDBQTWriterLegacy, PDBQTMolecule, RDKitMolCreate, `mk_prepare_receptor`).
  `docking` extra added; `backend/requirements-docking.lock.txt` frozen.
- **Confirmed Q1–Q3 defaults** (Alek: "Proceed"): Astex-style non-covalent
  benchmark anchored on a clean AR co-crystal; exhaustiveness 8 + 5-min/ligand
  cap + cancel; Vina-only backend behind the `DockingEngine` interface (DiffDock
  deferred).
- **Test-isolation fix (found via M4-0):** the API `client` fixture isolated the
  DB but not `POCKETMERE_HOME`, so `test_target_api` read the developer's real
  `~/.pocketmere` cache and only passed when it was empty. Fixture now isolates
  the home too; `65 passed` hermetically.

## 2026-12-10 — M4 (Docking) code complete; cloud-proven, ASUS-pending

- **M4-1..M4-4 implemented.** AutoDock Vina 1.2.5 (executable, subprocess) behind
  a `DockingEngine` interface; Meeko+RDKit prep; schema v3 docking_runs/poses
  (failures first-class); docking API + a **Docking** UI panel with a Mol* pose
  overlay.
- **Exit gate proven (cloud)** — redocking benchmark (`M4-validation-report.md`,
  frozen set `datasets/docking/redock_benchmark.json`): 7 drug-like attempts,
  7/7 docked, **6/7 ≤2 Å (85.7%)**, median 0.51 Å; AR anchors 0.068/0.427 Å;
  one honest miss 1HVY 2.80 Å; 3PTB (fragment) + 7BW1 (covalent finasteride)
  excluded on the record. Product path also proven end-to-end: import AR
  (CHEMBL1871/2AM9) → auto pocket → dock testosterone → top pose −10.9 kcal/mol,
  persisted with engine/box/seed/hashes.
- **Honest env finding carried through:** the `vina` pip binding has no Windows/
  cp313 wheel, so the engine is the official executable (pinned by sha256 in
  `engine_manifest.json`); a missing binary returns a clear 503, never a fake
  pose. Meeko LGPL-2.1 recorded (B-6).
- **Tests:** backend **84 passed, 3 skipped** (opt-in live/binary). Frontend
  `tsc` + `vite build` green.
- **Commits (local, unpushed):** `7f4b61c` M4-0, `01980b8` M4-1, `0db28ca` M4-2,
  `3c836eb` M4-3, + M4-4. **Not pushed** — held for Alek's explicit word. ASUS
  witness steps in `asus-handoff.md` → M4.

## 2026-12-11 — M5 (Ranking + reports) code complete; sanity check passed, ASUS-pending

- **Builder change:** Alek's Claude Code subscription ended; Milk built M5
  on his order ("Work on M5"), branch `milk/m5-ranking-reports`, local and
  unpushed. Docs-first: `M5-plan.md` + DR-0012 (ranking model, frozen
  sanity-check method) committed before code.
- **Ranking per §3.4:** candidates grouped from docking runs; best
  affinity, uncertainty (pose + replicate spread heuristic), support
  class (measured/robust/moderate/thin/unranked), measured activity,
  ADMET (or missing-evidence), adverse flags — all individual, no
  composite. Ordering: support class, then uncertainty-adjusted
  affinity; demotions carry written explanations. Unranked candidates
  listed with failure reasons, no invented scores.
- **API + UI:** `GET /api/targets/{id}/ranking`,
  `GET /api/targets/{id}/report.md` (methods, uncertainties, §2
  non-claims verbatim; language-rule test green); RankingPanel in the
  target detail with report download.
- **Sanity check PASSED (frozen DR-0012 method):** CHEMBL1856 actives
  vs inactives (6+6, median pChEMBL ≥7.5 / ≤5.5, first by ChEMBL id),
  docked into 7BW1 with Vina 1.2.5: 12/12 ok, median best affinity
  −11.57 vs −9.88 kcal/mol, ROC AUC 0.833 (criteria met). Caveats in
  `M5-validation-report.md`: visible size bias, n=12, covalent/cofactor
  context.
- **Tests:** backend 87 passed, 4 skipped (basetemp on disk; tmpfs
  basetemp trips the §4 disk guard in 4 ml tests — environment
  artifact). Frontend tsc + vite build green.
- **Not pushed** — held for Alek's explicit word. ASUS witness steps in
  `asus-handoff.md` → M5.

## 2026-12-11 — M6 (Generation + hardening) code complete; demo passed, ASUS-pending

- **Order:** Alek, "Build M6" (12:25 EST). Branch `milk/m6-generation`
  stacked on `milk/m5-ranking-reports`, local and unpushed. Docs-first:
  `M6-plan.md` + DR-0013 committed before code.
- **Tier L generator:** `analog-enumerator 1.0.0` — RDKit single-site
  MMP-style analog enumeration around a seed, explicitly not de novo
  AI generation. Budgets (count ≤100, time ≤120 s), seeded
  reproducibility, validity filters, InChIKey dedupe, novelty vs
  library, similarity-to-seed descriptive only.
- **REINVENT4 Tier P:** interface only — TOML config writer, subprocess
  contract with timeout, capped CSV parser, provenance. Absent ⇒ 503
  plainly, never faked. Not installed here or on the ASUS.
- **Labels:** schema v4 generation tables, `model_output=1`, label
  survives dedupe and propagates through API, UI badges, ranking, and
  report.md. Language rule green.
- **Hardening:** batched pose queries, generation input caps/budgets,
  64 MB disk floor, status taxonomy, invalid-seed/empty handling.
- **Demo PASSED** (`tools/run_m6_demo.py`): finasteride seed → 12
  analogs (pool 27, 0.05 s) → ADMET 12/12 → 6 docked into
  CHEMBL1856/7BW1 ok (−11.05…−11.63 kcal/mol) → ranking all labelled
  model output. Caveats in `M6-validation-report.md` (seed's own
  pocket; plumbing validation, not discovery).
- **Tests:** backend 101 passed, 4 skipped; frontend tsc + vite build
  green.
- **Not pushed** — held for Alek's explicit word (stacked on PR #5).
  ASUS witness steps in `asus-handoff.md` → M6.

## 2026-12-11 (later) — M5+M6 merged, witnessed; ranking flaw fix

- PR #5 + PR #6 merged to `main` (`8cca6f5`) at Alek's direction;
  installed on ASUS; Alek witnessed M5+M6 ("It worked") — M1–M6 closed
  on hardware.
- External ChatGPT review (shared by Alek) found: support class could
  be raised by ADMET presence; README/design/exit docs stale. Both
  verified in code. Fix on `milk/ranking-evidence-fix`: DR-0014
  (binding support vs property coverage), regression tests, docs
  refresh, cross-platform REINVENT4 fake-executable test. Local only,
  awaiting Alek's push/merge word.

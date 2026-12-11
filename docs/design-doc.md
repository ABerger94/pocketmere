# Pocketmere — Molecular Modeling Application — Design Document

**Status:** Design ruled by Alek, 2026-12-10 (all four §11 decisions closed). **All six milestones (M1–M6) implemented and merged to `main` 2026-12-11 (`8cca6f5`), installed and witnessed on the ASUS the same day.** Spec body below is the original design, preserved as written; implementation deltas live in `docs/decisions/` (DR-0001…DR-0014) and `docs/milestones/`.
**Name:** **Pocketmere** (Alek's pick, 2026-12-10, from an availability-checked batch — see `molecular-app-name-ledger.md`; search-level checks only, not legal clearance). Binding pocket + mere.
**Ruling (Alek, 2026-12-10): standalone application, separate from Vitalis** — own repo, own project folder on E: (`E:\pocketmere\`), shared governance patterns only.
**Author:** Milk, at Alek's direction. Intended builder: Claude, under the execution protocol in §10.
**Landscape basis:** GitHub survey verified 2026-12-10 (stars/activity read live): RDKit 3,733★, DeepChem 7,190★, Chemprop 2,545★, TDC 1,308★, DiffDock 1,617★, REINVENT4 924★, DiffSBDD 545★, OpenMM 2,063★, MDAnalysis 1,690★, Mol* 1,052★, 3Dmol.js 1,040★, PyMOL open-source 1,791★, Open Babel 1,421★.

---

## 1. Purpose

A local-first computational environment for mechanistic drug-discovery hypotheses: given a disease-relevant protein target, explore candidate molecules, predict their properties, dock them into the target's binding pocket, and rank a shortlist — with every number carrying its provenance, uncertainty, and evidence quality.

It is a **hypothesis machine, not an evidence machine** (same line as Vitalis). It generates and prioritizes candidates for real experimental follow-up. It does not diagnose, recommend treatment, predict individual outcomes, or claim any simulated candidate works in a human.

## 2. Non-goals and language rule

- No clinical claims, ever. The words "treatment," "therapy," "effective," and "cure" appear in app outputs only inside explicit negations. Neutral vocabulary: candidate, predicted binding, predicted property, response, ranked shortlist. Enforced by a test, mirroring Vitalis A8's planned `test_intervention_language.py`.
- No synthesis instructions. The app designs and ranks molecules; it does not tell anyone how to make them.
- No paid APIs or paid tools (Alek's standing build rule). Free public data APIs only.
- Not a general chemistry suite. Scope is small-molecule drug discovery against protein targets.

## 3. Research objectives

1. **Target exploration** — pull a protein target's known structures, ligands, and bioactivity data from public sources, with provenance.
2. **Candidate evaluation** — for any molecule: structure, descriptors, predicted ADMET properties, predicted binding pose/score against a chosen pocket.
3. **Candidate generation** (later milestone) — propose novel molecules optimized against stated criteria, labeled as model output.
4. **Ranking with honesty** — predicted effect, uncertainty, evidence quality, and adverse-property flags reported individually; no single composite score as the only output; a poorly supported large effect must not outrank a smaller robust result without a written explanation (Vitalis A8 ranking rule, carried over).

## 4. ASUS laptop constraints — READ FIRST (for Claude)

The app runs on Alek's ASUS laptop. These are measured facts, not assumptions:

| Constraint | Fact | Design implication |
|---|---|---|
| CPU | Intel i7-4700HQ (4 cores / 8 threads, 2013-era) | All local compute is CPU. Budget seconds-to-minutes per molecule, not milliseconds. Batch jobs must be resumable and cancellable. |
| GPU | **None.** Intel HD Graphics 4600 integrated, shared memory only (confirmed 2026-10-19) | No CUDA, no local diffusion models at interactive speed, no GPU MD, no AlphaFold locally. Anything GPU-class is a pluggable module or a public-API call (§5 compute tiers). |
| RAM | 16 GB | Cap in-memory datasets; stream/cache to disk; one heavy model loaded at a time. |
| Disk C: | 100 GB total, **7.58 GB free** after the 2026-12-09 cache cleanup | Do not install models/datasets on C:. App code + venv + data live on **E:** (Vitalis already lives at `E:\vitalis`). Check free space before any download; fail loudly, never fill the drive. |
| Disk E: | Exists; holds `E:\vitalis`, `E:\neural-nexus-repo`, `E:\agent-shared` | Default home for this app: `E:\<app-name>\`. |
| OS | Windows 11; user profile `C:\Users\Allen`; SSH account `Dan` | Folders created over SSH need an `icacls` grant of BUILTIN\Users Modify or Alek cannot save in them. GUI launches from SSH need an interactive-session scheduled task (session 1), not a direct spawn. |
| WMI | Broken: `Get-PSDrive` returns zero/blank | Read disk space via .NET `DriveInfo`, never WMI/`Get-PSDrive`. |
| Python | Vitalis pattern: per-project `.venv`, editable install (`pip install -e .`) | Follow the same pattern. RDKit ships Windows wheels; pin versions that install cleanly on this machine and verify the install before writing code against them. |
| Network | Tailscale access feels slow to Alek; prefer local/in-app routes | The app is local-first: UI served on localhost, opened in his browser. No Tailscale dependency for normal use. Public data APIs (ChEMBL/PubChem/PDB) are fetched once and cached locally with provenance. |
| Budget | $0 — no paid APIs, no paid tools, no cloud GPU rental without Alek's explicit word | Free tiers and public APIs only. If a capability needs money, it becomes a recorded blocker, not a purchase. |
| Editor | VS Code installed; Cursor not found on the laptop | Assume VS Code. Alek also uses Base44/Codex with copy-paste-ready prompts; complete builds, never snippets. |

**Compute tiers (the architecture follows from the table):**
- **Tier L (local, CPU):** RDKit cheminformatics, descriptors/fingerprints, 3D embedding, Chemprop/DeepChem inference with small pretrained models, AutoDock Vina docking, Mol* visualization. This is the product.
- **Tier P (pluggable):** DiffDock, REINVENT4, DiffSBDD, OpenMM — interfaces defined now, implementations run only where hardware exists (future desktop, or CPU-slow with explicit time budgets and progress/cancel). The app must work fully with Tier P absent.
- **Tier A (public API):** AlphaFold Database structures, PDB, ChEMBL bioactivity, PubChem compounds/properties. Fetched, cached, provenance-stamped; app remains usable offline on cached data.

## 5. Architecture

Local-first, two processes, one project folder on E::

- **Backend:** Python (FastAPI or stdlib — Claude's call, justified in the milestone doc), RDKit core. SQLite project store (same pattern as Neural Nexus): molecules, targets, runs, predictions, provenance records. Every prediction row stores: model + version, input hash, parameters, timestamp, uncertainty, evidence refs.
- **Frontend:** React + Tailwind + Vite + TypeScript (Alek's stack), mobile-first, served on localhost. **Mol*** for 3D structure/pocket/pose viewing (TypeScript, the PDB's own viewer); 2D structure rendering from RDKit SVG.
- **Governance (borrowed from Vitalis A1):** three review levels — unreviewed, technically reviewed, biologically reviewed; the last settable only by a named human expert, never by AI. Reviews pinned to content hashes, voided by edits. Automated extraction/import only *proposes* claims; trust requires human review (Vitalis A7 rule).
- **Reproducibility:** every run records seed, parameters, code version, and input hashes; results reproducible bit-for-bit on this machine, to tolerance elsewhere (Vitalis golden-test lesson).

### Modules

1. **Molecule workspace** — import by SMILES/name/file; 2D + 3D view; descriptors (MW, logP, TPSA, rotatable bonds, Lipinski/Veber flags); substructure/similarity search over the local library.
2. **Property panel** — predicted ADMET endpoints (solubility, permeability, hERG, Ames, etc.) via Chemprop/DeepChem pretrained models; each prediction labeled with model, training-data source (TDC benchmark), and uncertainty. No unlabeled numbers anywhere in the UI.
3. **Target library** — search ChEMBL/PDB; import a target with its structures and known ligands; pocket selection in Mol*; all imports provenance-stamped and cached.
4. **Docking** — AutoDock Vina locally (Tier L): prepare receptor/ligand, dock, view poses in Mol*, record scores with full parameters. DiffDock behind the same interface (Tier P).
5. **Ranking & reports** — candidate shortlist per §3.4; exportable report (markdown/PDF) stating methods, parameters, uncertainties, and the non-claims of §2 verbatim.
6. **Generation** (Milestone 6) — REINVENT4-style de novo proposals scored by the property panel + docking; every generated molecule labeled model output, filtered by the same honesty rules.

## 6. Data sources (all free, Tier A)

- **ChEMBL** — bioactivity data, targets, known ligands.
- **PubChem** — compound structures and properties.
- **PDB / AlphaFold Database** — protein structures.
- **TDC (Therapeutics Data Commons)** — ADMET benchmark datasets for validation (§8), not for silent training.
- **ZINC** — purchasable screening libraries (later, if virtual screening enters scope).

## 7. Licensing — verify before bundling

From memory, **to be verified against each repo before any code ships**: RDKit BSD-3; DeepChem MIT; Chemprop MIT; TDC MIT; Mol* MIT; 3Dmol.js BSD-3; AutoDock Vina Apache-2.0; REINVENT4 Apache-2.0; DiffDock MIT; DiffSBDD MIT; OpenMM MIT/LGPL parts. **Copyleft flags:** Open Babel is GPL-2 and MDAnalysis is GPL-2 — use as separate processes/tools if at all, never linked into distributed code, until Alek decides distribution. Personal-use-only is the default assumption; any public release reopens this section.

## 8. Validation discipline (frozen before results)

- **Property models:** evaluate on held-out TDC ADMET splits frozen before any comparison; calibration and validation sets disjoint; never tune on the test split and quote agreement as validation.
- **Docking:** redock known co-crystal ligands from PDB; report pose RMSD distribution honestly, including failures.
- **Ranking:** sanity-check against known actives/inactives for one well-studied target before trusting any novel shortlist.
- **Band-reporting:** where a parameter is assumed rather than anchored, report outcome bands across a stated range (Vitalis setpoint lesson), never a single point estimate.

## 9. Milestones (each: docs-first, exit gate, PR, no merge without Alek)

- **M1 — Molecule core + viewer.** Project store, RDKit import/descriptors, React shell, Mol* 3D view. *Exit:* load aspirin + one ChEMBL drug, view 2D/3D, descriptors match RDKit reference values; install verified on the ASUS.
- **M2 — Property panel.** Chemprop/DeepChem ADMET predictions with provenance + uncertainty labels. *Exit:* frozen TDC held-out evaluation reported, whatever the numbers say.
- **M3 — Target library.** ChEMBL/PDB import, caching, pocket selection. *Exit:* one real target imported end-to-end with provenance; works offline from cache.
- **M4 — Docking.** Vina pipeline + pose viewing. *Exit:* redocking benchmark (§8) reported with failures included.
- **M5 — Ranking + reports.** Shortlist logic per §3.4, exportable honest report, language-rule test green. *Exit:* known actives/inactives sanity check passed or failure analyzed in writing.
- **M6 — Generation + hardening.** REINVENT4 module (Tier P interface, CPU time budgets), performance pass, final report. *Exit:* generated candidates flow through property + docking + ranking with model-output labels intact.

## 10. Execution protocol (for Claude)

- One campaign branch; commit per milestone; CI green at every commit; buildout log updated per milestone.
- Docs-first: milestone plan + any decision records committed before code, as in Vitalis A8.
- Stop only for a hard regression or a genuine blocker; gaps become recorded assumptions/blockers, never invented numbers.
- **Nothing merges, pushes to main, or ships without Alek's explicit word.** A receipt (tests green, PR open) is not a witness — Alek running it on the ASUS is.
- Respect §4 absolutely: E: drive, CPU budgets, no GPU assumptions, no paid services, check disk before downloads.
- Alek's rulings needed before M1 code (§11) are blockers, not details to decide unilaterally.

## 11. Decisions needed from Alek

1. ~~Standalone app or Vitalis module?~~ **Decided 2026-12-10: standalone**, separate repo from Vitalis.
2. ~~Name~~ **Decided 2026-12-10: Pocketmere** (availability-checked batch of six; Candidara and Bindara also passed, Dockmere/Ligandra/Molara dead — ledger in `molecular-app-name-ledger.md`).
3. ~~First target/disease area~~ **Decided 2026-12-10: multi-disease by design** (Alek: alopecia, cancer, obesity, etc.). Disease areas are *data*, not code: the target-library module (§5.3) treats every target uniformly via ChEMBL/PDB, so adding a disease area means importing its targets, never forking the app. Sequencing note: M3–M5 still validate against one first target with deep ground truth — androgen receptor / 5α-reductase recommended (pairs with Vitalis A4; finasteride-class known ligands for redocking and known-actives checks) — then cancer (e.g., a kinase with co-crystal structures) and obesity (e.g., GLP-1R) targets enter through the same import path.
4. ~~Frontend confirmation~~ **Decided 2026-12-10: React/Tailwind/Vite + Mol*, local Python backend** (Base44 rejected — it cannot run RDKit; the backend must live on the ASUS).

## 12. Honest boundary

Claude can build this software platform. It cannot validate that any candidate molecule treats any disease — that requires wet-lab and clinical work no software here performs. The app's value is the same as Vitalis's: better hypotheses, ranked honestly, with the receipts attached.

---

> **Repo note (added at M1 build time, 2026-12-10):** This file is the authoritative copy of the design document, committed into the repository at `docs/design-doc.md` so the spec travels with the code. It mirrors the document Milk authored at Alek's direction. The intended on-laptop home remains `E:\pocketmere\`; see `docs/decisions/0001-authoring-environment-vs-asus-witness.md` for how cloud authoring and ASUS witnessing divide.

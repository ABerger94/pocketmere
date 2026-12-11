# ASUS Handoff — close the M1 exit gate (blocker B-1)

Everything in M1 was authored and verified in a Linux cloud container. The one
exit-gate criterion that only you can witness is **"runs from a fresh shell on
the ASUS"** (design doc §9/§10). This runbook closes it. It is a download +
run — no compiler needed (all compiled deps have Windows wheels, DR-0003).

Target: Windows 11, Python **3.13** (or 3.12), everything on the **E:** drive
(never C:). Est. time: ~10–20 min, mostly the npm install.

## 0. Prereqs (one-time)

- Python 3.13 (or 3.12) on PATH: `py -3.13 --version`.
- Node.js (18+) + npm: `node --version`.
- The repo at `E:\pocketmere` (clone or copy; it must live on E:).

## 1. Backend venv on E: (editable install, Vitalis pattern)

```powershell
cd E:\pocketmere
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

Expected: a clean install pulling prebuilt wheels (rdkit, numpy, pydantic_core
are `cp313 win_amd64`). If pip tries to *compile* anything, stop — that means a
Python version without a matching wheel (see A-1); switch to 3.13/3.12.

## 2. Self-check (no server)

```powershell
pocketmere doctor
```

Expected (values should match these exactly except disk free):

```
RDKit        : 2026.09.3
Aspirin MW   : 180.159 g/mol (expected ~180.159)
Database     : OK (E:\pocketmere\data\pocketmere.db)
RESULT       : OK
```

## 3. Backend tests (the golden descriptor gate)

```powershell
pytest
```

Expected: **28 passed**. The golden test
(`backend/tests/test_descriptors_golden.py`) asserts aspirin + caffeine
descriptors match the frozen RDKit reference values. If any golden value differs
on the ASUS, that is a real finding — tell me; do not edit the goldens.

## 4. Frontend build

```powershell
cd E:\pocketmere\frontend
npm install
npm run build        # tsc --noEmit then vite build -> frontend\dist
cd ..
```

Check free space on E: first if it's tight — `npm install` pulls Mol* and its
deps (a few hundred MB under `node_modules`). The built `dist` is small.

## 5. Launch and witness the exit gate

```powershell
pocketmere serve      # http://127.0.0.1:8765  (local only)
```

Open `http://127.0.0.1:8765` in your browser and confirm:

1. **Import aspirin** (it's the default: kind "Name", value "aspirin" -> Import).
   - 2D structure draws; 3D conformer appears in the Mol* viewer (drag to rotate).
   - Descriptors show MW 180.159 g/mol, logP 1.3101, TPSA 63.6 Å², each labelled
     "RDKit 2026.09.3". Lipinski + Veber both pass.
2. **Import caffeine** (kind "SMILES", value `CN1C=NC2=C1C(=O)N(C(=O)N2C)C`, or
   just the "caffeine" name chip). Formula C8H10N4O2, MW 194.194. 2D + 3D render.
3. The **honest-boundary banner** is visible at the bottom.

If all three hold, **B-1 is closed** and the M1 exit gate is met on the ASUS.

## Notes / gotchas

- **Intel HD 4600 + Mol*:** Mol* uses WebGL; the integrated GPU handles small
  molecules fine. If 3D shows "3D view unavailable" but 2D + descriptors work,
  the app is still functional — tell me the browser/WebGL message and we'll sort
  the viewer separately (it is isolated from the rest of the app by design).
- **SmartScreen / PowerShell execution policy** may block `Activate.ps1`. If so:
  `Set-ExecutionPolicy -Scope Process RemoteSigned` for that shell, or use
  `.\.venv\Scripts\activate.bat` from cmd.
- **Nothing here pushes or merges.** This is local witnessing only (design §10).

## M2 — ADMET property panel (witness B-3)

M2 adds predicted ADMET endpoints. The **baseline** backend is torch-free and
installs with the rest; the **Chemprop** backend is opt-in (adds CPU PyTorch).

### Step A — baseline (quick, torch-free)
From `E:\pocketmere` with the venv active:
```
pip install -e ".[ml]"
pocketmere train-admet --backend baseline      # trains all 4 endpoints (~1 min on cloud CPU)
pocketmere eval-admet  --backend baseline       # prints frozen-test metrics
pocketmere serve
```
Import aspirin; the **Predicted ADMET** panel shows four endpoints, each with a
value ± uncertainty, the model name, the training-split hash, and an
applicability badge. These are **model estimates, not measurements** (the panel
says so).

### Step B — Chemprop (opt-in; this is the real B-3 witness)
```
pip install -e ".[chemprop]"                    # PyPI torch wheel on Windows is already CPU — no index override
pocketmere train-admet --backend chemprop       # 5-member D-MPNN per endpoint — SLOW on the i7-4700HQ
pocketmere eval-admet  --backend chemprop
```
**Expect this to be slow.** On the cloud CPU the four ensembles took roughly
2 / 8 / 11 / 18 minutes (hERG / Caco-2 / Ames / solubility); the 2013 ASUS will
be slower. If it is impractical, **stop — baseline-only M2 is an accepted
outcome** (your ruling); tell me the wall time you saw and we train Chemprop on
the future desktop instead. The disk guard refuses to train if < 3 GB is free
on `E:` (fail-loud, §4).

With Chemprop models present, the panel's **model selector** defaults to
Chemprop and falls back to baseline. Per the validation report
(`docs/milestones/M2-validation-report.md`), Chemprop is better on solubility
and Ames, the baseline is better on Caco-2 and hERG — so both ship.

If Step A renders a labelled ADMET panel and (optionally) Step B trains or you
report it's too slow, **B-3 is closed** and the M2 exit gate is met on the ASUS.

---

## M3 — Target library (witness)

This closes M3 exit criterion 5 (install + **offline** run on the i7-4700HQ).
The cloud already proved criteria 1–4 (see `docs/milestones/M3-exit-report.md`);
your laptop is the witness that it installs and reloads offline on real hardware.

```
E:
cd E:\pocketmere
.venv\Scripts\activate
git pull                                   # once Alek says push (branch claude/fervent-darwin-gtzrs9)
pip install -e ".[targets]"                # adds gemmi==0.7.5 (cp313 win_amd64 wheel)
pocketmere serve
```

In the UI, click the **Targets** tab:

1. **Import** — the form is pre-filled with `CHEMBL1856` and PDB `7BW1`
   (5α-reductase 2 + finasteride). Click **Import**. It fetches once from ChEMBL
   + RCSB and caches to `E:\pocketmere\data\targets\CHEMBL1856\`. First import
   needs the network; it may take a few seconds.
2. **Look** — the detail view should show: the protein name + organism + UniProt
   P31213; the **Mol\*** structure of 7BW1; the **known ligands** table
   (co-crystal `NDX` first, then ChEMBL actives with their Ki/IC50 and units);
   and the **binding pocket** box with `derived from cocrystal:NDX`.
3. **Prove offline** — this is the real M3 test. **Turn off Wi-Fi / pull the
   network.** Stop the server (Ctrl-C) and `pocketmere serve` again. Reload the
   page, open the **Targets** tab, click the target. Everything — structure,
   ligands, pocket — must render **from the local cache, with no network**.

If the target imports, renders, and then **reloads with the network off**,
**M3 criterion 5 is closed** and the M3 exit gate is met on the ASUS.

> Disk guard (§4): import refuses if `E:` has < 3 GB free, and fails loudly
> rather than writing a partial cache. Expected cache footprint for this target
> is a few hundred KB (one mmCIF + a JSON record).


---

## M4 — Docking (witness)

Closes M4 exit criterion 5 (install + a real dock on the i7-4700HQ). The cloud
already proved criteria 1–4 (`docs/milestones/M4-exit-report.md` +
`M4-validation-report.md`).

### One-time: get the Vina engine (not pip — it has no Windows wheel)

Download the pinned Windows executable and drop it in the engines folder:

1. From `https://github.com/ccsb-scripps/AutoDock-Vina/releases/tag/v1.2.5`,
   download **`vina_1.2.5_win.exe`**.
2. Save it as `E:\pocketmere\data\engines\vina_1.2.5_win.exe`
   (create the folder if needed). Pocketmere verifies its sha256
   (`b5a23b22…b38f`) before running it and refuses a mismatch.
   - Alternatively set `POCKETMERE_VINA` to the full path of the exe.

### Install + run

```
E:
cd E:\pocketmere
.venv\Scripts\activate
git pull                              # once Alek says push
pip install -e ".[targets,docking]"   # gemmi + meeko (both have cp313 win wheels / pure-python)
pocketmere serve
```

In the UI, open the **Targets** tab, import a target (the default CHEMBL1856 /
7BW1 works, or import the androgen receptor `CHEMBL1871` / `2AM9`), then scroll
to **Docking (AutoDock Vina)** in the target detail:

1. Paste a ligand **SMILES** (e.g. testosterone
   `C[C@]12CC[C@H]3[C@H]([C@@H]1CC[C@@H]2O)CCC4=CC(=O)CC[C@]34C`).
2. Click **Dock into this pocket**. On the 2013 CPU expect **tens of seconds to
   a few minutes** (there is a 5-minute cap). It docks into the pocket box.
3. You should get a run marked **ok** with a **pose table** (Vina kcal/mol per
   mode) and a **Mol\*** view of the top pose overlaid on the receptor. Scores
   are docking scores, not measured binding (the panel says so).

If a dock returns **ok** with poses and the Mol\* overlay renders, **M4
criterion 5 is closed** and the M4 exit gate is met on the ASUS. If the engine
isn't installed the app says so plainly (503) rather than inventing a result —
that's expected until step "get the Vina engine" is done.

---

## M5 — Ranking + reports (witness)

No new dependencies. After pulling the M5 branch and restarting
(`pocketmere serve` / the PocketmereServe task):

1. Open **Targets**, open 5α-reductase 2 (CHEMBL1856). Below the
   Docking panel, the **Ranked shortlist** table should list every
   ligand you have docked (testosterone included) with support class,
   best affinity, uncertainty, adjusted affinity, flags, and ordering
   notes where a better raw score was demoted.
2. Dock one or two more ligands (e.g. finasteride SMILES from the
   known-ligands table) and hit **Refresh** — the shortlist reorders
   and any demotion explains itself in the row.
3. Click **Download report (.md)** and open the file: methods,
   candidate table + detail, unranked list if any, and the non-claims
   section verbatim.

If the shortlist renders with components shown individually and the
report downloads, **M5 is witnessed on the ASUS**.

---

## M6 — Generation + hardening (witness)

No new dependencies (REINVENT4 stays absent and says so). After M5 is
merged, pull the M6 branch, restart (`pocketmere serve` / the
PocketmereServe task), then:

1. Open **Targets**, open 5α-reductase 2 (CHEMBL1856). The
   **Generation** panel should list two generators: the local analog
   enumerator (Tier L, available) and REINVENT4 (Tier P, unavailable
   with the reason shown — that plain "unavailable" is correct).
2. Leave the default finasteride seed SMILES, count 12, and click
   **Generate**. Expect ~12 analogs in well under a second, each with
   a violet **model output** badge, its transformation, and similarity
   to the seed.
3. On one candidate click **ADMET**, then **Dock** — it docks into the
   7BW1 pocket (tens of seconds on the ASUS CPU), and the **Ranked
   shortlist** below should include it with the model-output badge
   intact.
4. Download the report (.md): the generated candidate is marked as
   model output in the table and the methods note.

If generation runs, badges show, and the docked analog appears in the
shortlist still labelled, **M6 is witnessed on the ASUS** and the
M1–M6 exit gates are all closed on hardware.

## Post-M6 status (2026-12-11)

M5+M6 merged to `main` (`8cca6f5`), installed on the ASUS, witnessed by
Alek ("It worked"). Pending: `milk/ranking-evidence-fix` (DR-0014
ranking evidence separation + docs) — after Alek's merge word, pull,
rebuild frontend, restart `PocketmereServe`, confirm the shortlist shows
separate Binding support / Property coverage columns and testosterone
stays `moderate`.

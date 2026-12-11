# M5 — Ranking + reports — milestone plan

**Status:** In progress (docs-first; Alek's order 2026-12-11 "Work on M5";
builder is Milk — Alek's Claude Code subscription has ended).
**Design doc:** §3.4 (ranking honesty), §5 module 5, §8 (validation),
§9 M5 exit gate, §2 (language rule), §10 (protocol).

## Goal

> **Ranking & reports** — candidate shortlist per §3.4; exportable report
> (markdown/PDF) stating methods, parameters, uncertainties, and the
> non-claims of §2 verbatim. (§5 module 5)

Turn the evidence already in the store — M4 docking runs/poses, M2 ADMET
predictions, M1 descriptors/flags, M3 known-ligand bioactivity — into a
per-target candidate shortlist where every component is reported
individually, plus an exportable honest report.

## Exit gate (design doc §9)

> **M5 — Ranking + reports.** Shortlist logic per §3.4, exportable honest
> report, language-rule test green. *Exit:* known actives/inactives sanity
> check passed or failure analyzed in writing.

Concretely, M5 is done when:

1. A ranking endpoint + UI panel lists candidates for a target with, per
   candidate: predicted effect (best Vina affinity, kcal/mol, engine +
   version), uncertainty (pose spread + replicate spread, defined in
   DR-0012), evidence quality (support class + what backs it), and
   adverse-property flags (ADMET + descriptor flags) — each shown
   individually, never collapsed into one composite score as the only
   output (§3.4).
2. Ordering follows DR-0012: support class first, then
   uncertainty-adjusted affinity, so a poorly supported large effect does
   not outrank a smaller robust result; every ordering decision that
   demotes a better raw score carries a written explanation on the row.
3. A markdown report export states methods, parameters, uncertainties,
   per-candidate components, and the §2 non-claims verbatim; the
   language-rule checker passes on the generated report.
4. **Sanity check (§8, method frozen in DR-0012 before results):** known
   actives vs. inactives for 5α-reductase 2 (CHEMBL1856) from ChEMBL,
   docked into the 7BW1 pocket with the M4 pipeline, ranked by the M5
   logic; pass criteria frozen in DR-0012. Failure, if it fails, is
   analyzed in writing in `M5-validation-report.md` — that also closes
   the gate per §9.
5. Nothing invented: candidates with no successful dock are listed as
   unranked with the reason, never given a fabricated score. Failed
   docking runs stay visible in the evidence record.
6. Within §4 budgets: CPU-only, $0, no new dependencies. Install + witness
   on the ASUS remains Alek's step (branch held locally until his word).

## Approach (decision record)

- **DR-0012** — ranking model (candidate identity/grouping, uncertainty
  definition, support classes, ordering rule + explanation requirement,
  adverse-flag thresholds), report format, and the frozen sanity-check
  methodology + pass criteria.

## Work breakdown (tests green, buildout log updated, commit per step)

1. **Docs-first (this plan + DR-0012).**
2. **Ranking backend.** `backend/pocketmere/ranking.py` (pure logic +
   store-reading service), API: `GET /api/targets/{id}/ranking`,
   `GET /api/targets/{id}/report.md`. Tests: ordering honesty
   (thin-support demotion + explanation), uncertainty math, flags,
   unranked candidates, report content + language rule.
3. **Frontend.** Ranking tab/panel per target: component table (no lone
   composite), flags, explanations, report download button. `tsc` +
   `vite build` green.
4. **Sanity check.** Fetch + freeze the ChEMBL actives/inactives set,
   dock with the M4 pipeline (Vina 1.2.5, pinned sha256), rank, score
   against the frozen criteria, write `M5-validation-report.md` +
   `M5-exit-report.md`, ASUS handoff section.

## Risks / honest caveats

- **5α-reductase 2 is a hard sanity target:** finasteride-class inhibition
  is mechanism-based/covalent and the enzyme is membrane-bound with an
  NADP cofactor (M4 record). Classical Vina scores may not separate
  actives from inactives. The frozen criteria + written failure analysis
  exist precisely so this is measured, not assumed.
- ADMET predictions exist only for library molecules with a computed
  panel; SMILES-docked candidates without a library match show
  "ADMET not computed" as missing evidence, not as a clean bill.
- Ranking is over candidates already docked; M5 does not add batch
  docking/screening (that is M6-adjacent scope).

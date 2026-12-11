import { useEffect, useState } from "react";
import { api } from "../api";
import type { Target, TargetBundle } from "../types";
import MolstarStructureViewer from "./MolstarStructureViewer";
import DockingPanel from "./DockingPanel";
import RankingPanel from "./RankingPanel";
import GenerationPanel from "./GenerationPanel";

function ReviewBadge({ state }: { state: string }) {
  const cls =
    state === "biologically_reviewed"
      ? "bg-emerald-50 text-emerald-700"
      : state === "technically_reviewed"
      ? "bg-amber-50 text-amber-700"
      : "bg-slate-200 text-slate-500";
  return <span className={`rounded px-2 py-0.5 text-xs ${cls}`}>{state.replace(/_/g, " ")}</span>;
}

function ImportForm({ onDone }: { onDone: () => void }) {
  const [chembl, setChembl] = useState("CHEMBL1856");
  const [pdb, setPdb] = useState("7BW1");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.importTarget({
        chembl_target_id: chembl.trim() || undefined,
        pdb_id: pdb.trim() || undefined,
      });
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Import failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="rounded-lg bg-white p-4 ring-1 ring-slate-200">
      <h3 className="mb-2 text-sm font-semibold text-slate-900">Import a target</h3>
      <label className="block text-xs text-slate-500">ChEMBL target id</label>
      <input
        value={chembl}
        onChange={(e) => setChembl(e.target.value)}
        placeholder="e.g. CHEMBL1856"
        className="mb-2 w-full rounded border border-slate-300 px-2 py-1 text-sm"
      />
      <label className="block text-xs text-slate-500">PDB structure id (optional)</label>
      <input
        value={pdb}
        onChange={(e) => setPdb(e.target.value)}
        placeholder="e.g. 7BW1"
        className="mb-3 w-full rounded border border-slate-300 px-2 py-1 text-sm"
      />
      <button
        type="submit"
        disabled={busy}
        className="w-full rounded bg-pocket px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
      >
        {busy ? "Importing (ChEMBL + PDB)…" : "Import"}
      </button>
      {error && <p className="mt-2 text-xs text-red-600">{error}</p>}
      <p className="mt-2 text-xs text-slate-400">
        Fetched once from ChEMBL + RCSB, then cached locally — the target works offline afterward.
      </p>
    </form>
  );
}

function Detail({ bundle }: { bundle: TargetBundle }) {
  const [rankingKey, setRankingKey] = useState(0);
  const t = bundle.target;
  const struct = bundle.structures[0];
  const pocket = bundle.pockets[0];
  return (
    <div className="space-y-5">
      <div>
        <div className="flex items-center gap-2">
          <h2 className="text-lg font-semibold text-slate-900">{t.pref_name}</h2>
          <ReviewBadge state={t.review_state} />
        </div>
        <p className="text-xs text-slate-400">
          {t.organism} · {t.target_type} · ChEMBL {t.chembl_target_id}
          {t.uniprot_accession ? ` · UniProt ${t.uniprot_accession}` : ""}
        </p>
      </div>

      {struct && (
        <section>
          <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-400">
            Structure (Mol*)
          </h3>
          <MolstarStructureViewer
            url={struct.cached ? api.targetStructureUrl(t.id, struct.id) : null}
            format={struct.file_format === "pdb" ? "pdb" : "mmcif"}
            label={`${struct.source} ${struct.source_id}`}
          />
          <p className="mt-1 text-xs text-slate-400">
            {struct.source} {struct.source_id}
            {struct.method ? ` · ${struct.method}` : ""}
            {struct.resolution ? ` · ${struct.resolution} Å` : ""}
            {struct.title ? ` — ${struct.title}` : ""}
          </p>
          <p className="break-all text-[10px] text-slate-300">sha256 {struct.sha256}</p>
          {!struct.cached && (
            <p className="text-xs text-amber-700">
              Structure file not in local cache — re-import online to fetch it.
            </p>
          )}
        </section>
      )}

      {pocket && (
        <section className="rounded-lg bg-white p-4 ring-1 ring-slate-200">
          <h3 className="mb-1 text-sm font-semibold text-slate-900">Binding pocket</h3>
          <p className="text-xs text-slate-500">
            {pocket.kind.replace(/_/g, " ")} · derived from {pocket.derived_from}
          </p>
          {pocket.definition.center && pocket.definition.size && (
            <p className="mt-1 font-mono text-xs text-slate-700">
              center [{pocket.definition.center.map((n) => n.toFixed(2)).join(", ")}] · size [
              {pocket.definition.size.map((n) => n.toFixed(1)).join(", ")}] Å
            </p>
          )}
          <p className="mt-1 text-xs text-slate-400">
            Box for docking (M4). A co-crystal box reflects the bound ligand's extent; refine by
            residue selection for apo structures.
          </p>
        </section>
      )}

      <section className="rounded-lg bg-white p-4 ring-1 ring-slate-200">
        <h3 className="mb-2 text-sm font-semibold text-slate-900">
          Known ligands <span className="text-xs font-normal text-slate-400">({bundle.ligands.length})</span>
        </h3>
        <div className="max-h-72 overflow-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-slate-400">
              <tr>
                <th className="py-1">Molecule</th>
                <th>Activity</th>
                <th>Assay</th>
              </tr>
            </thead>
            <tbody>
              {bundle.ligands.map((l) => (
                <tr key={l.id} className="border-t border-slate-100">
                  <td className="py-1 pr-2 text-slate-700">
                    {l.is_cocrystal ? (
                      <span className="rounded bg-cyan-50 px-1 text-pocket">co-crystal {l.pdb_ligand_code}</span>
                    ) : (
                      l.chembl_molecule_id ?? l.pref_name ?? "—"
                    )}
                  </td>
                  <td className="text-slate-600">
                    {l.activity_type && l.activity_value != null
                      ? `${l.activity_type} ${l.activity_value} ${l.activity_unit ?? ""}`
                      : "—"}
                  </td>
                  <td className="text-slate-400">{l.assay_chembl_id ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-2 text-xs text-slate-400">
          Bioactivity from ChEMBL, shown with its measured type and unit — not a claim of efficacy.
        </p>
      </section>

      <DockingPanel targetId={t.id} pocket={pocket} structure={struct} />
      <GenerationPanel
        targetId={t.id}
        pocket={pocket}
        onDocked={() => setRankingKey((k) => k + 1)}
      />
      <RankingPanel key={rankingKey} targetId={t.id} />
    </div>
  );
}

export default function TargetPanel() {
  const [targets, setTargets] = useState<Target[]>([]);
  const [selected, setSelected] = useState<TargetBundle | null>(null);
  const [error, setError] = useState<string | null>(null);

  function refresh() {
    api
      .listTargets()
      .then((r) => setTargets(r.targets))
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to list targets"));
  }

  useEffect(refresh, []);

  function open(id: number) {
    setError(null);
    api
      .getTarget(id)
      .then(setSelected)
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load target"));
  }

  return (
    <div className="grid grid-cols-1 gap-6 md:grid-cols-[22rem_1fr]">
      <aside className="space-y-4">
        <ImportForm
          onDone={() => {
            refresh();
          }}
        />
        {targets.length > 0 && (
          <div className="rounded-lg bg-white p-4 ring-1 ring-slate-200">
            <h3 className="mb-2 text-sm font-semibold text-slate-900">Targets</h3>
            <ul className="space-y-1">
              {targets.map((t) => (
                <li key={t.id}>
                  <button
                    onClick={() => open(t.id)}
                    className={`w-full rounded px-2 py-1 text-left text-sm ${
                      selected?.target.id === t.id ? "bg-cyan-50 text-pocket" : "text-slate-700 hover:bg-slate-50"
                    }`}
                  >
                    {t.pref_name}
                    <span className="block text-xs text-slate-400">
                      {t.organism} · {t.chembl_target_id}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
      </aside>

      <main>
        {error && <p className="mb-3 text-sm text-red-600">{error}</p>}
        {selected ? (
          <Detail bundle={selected} />
        ) : (
          <div className="rounded-lg border-2 border-dashed border-slate-200 p-10 text-center text-slate-400">
            Import a target (default: <span className="font-medium text-slate-600">CHEMBL1856</span> /{" "}
            <span className="font-medium text-slate-600">7BW1</span>, 5α-reductase 2 + finasteride) to see
            its structure, known ligands, and binding pocket — all provenance-stamped and cached.
          </div>
        )}
      </main>
    </div>
  );
}

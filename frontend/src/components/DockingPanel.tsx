import { useEffect, useState } from "react";
import { api } from "../api";
import type { DockingRun, Pocket, TargetStructure } from "../types";
import MolstarPoseViewer from "./MolstarPoseViewer";

interface Props {
  targetId: number;
  pocket: Pocket | undefined;
  structure: TargetStructure | undefined;
}

function StatusChip({ status }: { status: string }) {
  const ok = status === "ok";
  return (
    <span
      className={`rounded px-2 py-0.5 text-xs ${
        ok ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"
      }`}
    >
      {status}
    </span>
  );
}

function RunCard({
  run,
  targetId,
  structure,
}: {
  run: DockingRun;
  targetId: number;
  structure: TargetStructure | undefined;
}) {
  const [poseId, setPoseId] = useState<number | null>(
    run.poses.find((p) => p.mode_rank === 1)?.id ?? null
  );
  const structUrl =
    structure && structure.cached ? api.targetStructureUrl(targetId, structure.id) : null;

  return (
    <div className="rounded-lg bg-white p-4 ring-1 ring-slate-200">
      <div className="flex flex-wrap items-center gap-2">
        <StatusChip status={run.status} />
        <span className="text-sm font-medium text-slate-800">
          {run.ligand_source}: <span className="font-mono text-xs">{run.ligand_ref}</span>
        </span>
        <span className="text-xs text-slate-400">
          {run.engine_name} {run.engine_version} · seed {run.seed} · tier {run.engine_tier}
        </span>
      </div>

      {run.status !== "ok" && run.status_detail && (
        <p className="mt-2 text-xs text-red-600">{run.status_detail}</p>
      )}

      {run.status === "ok" && run.poses.length > 0 && (
        <>
          <div className="mt-3 overflow-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-slate-400">
                <tr>
                  <th className="py-1">Mode</th>
                  <th>Vina (kcal/mol)</th>
                  <th>RMSD l.b.</th>
                  <th>RMSD u.b.</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {run.poses.map((p) => (
                  <tr key={p.id} className="border-t border-slate-100">
                    <td className="py-1">{p.mode_rank}</td>
                    <td className="font-mono text-slate-700">{p.affinity_kcal_mol.toFixed(2)}</td>
                    <td className="text-slate-500">{p.rmsd_lb ?? "—"}</td>
                    <td className="text-slate-500">{p.rmsd_ub ?? "—"}</td>
                    <td>
                      {p.pose_sdf_path && (
                        <button
                          onClick={() => setPoseId(p.id)}
                          className={`rounded px-2 py-0.5 ${
                            poseId === p.id ? "bg-cyan-50 text-pocket" : "text-slate-500 hover:bg-slate-50"
                          }`}
                        >
                          view
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Vina affinity is a docking score, not measured binding. Pose shown in Mol* overlaid on
            the receptor.
          </p>
          {structUrl && poseId && (
            <div className="mt-2">
              <MolstarPoseViewer
                structureUrl={structUrl}
                structureFormat={structure?.file_format === "pdb" ? "pdb" : "mmcif"}
                poseUrl={api.poseSdfUrl(poseId)}
              />
            </div>
          )}
        </>
      )}
    </div>
  );
}

export default function DockingPanel({ targetId, pocket, structure }: Props) {
  const [smiles, setSmiles] = useState("");
  const [runs, setRuns] = useState<DockingRun[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function refresh() {
    api
      .listDockingRuns(targetId)
      .then((r) => setRuns(r.runs))
      .catch(() => undefined);
  }

  useEffect(refresh, [targetId]);

  async function dock(e: React.FormEvent) {
    e.preventDefault();
    if (!pocket) return;
    setBusy(true);
    setError(null);
    try {
      await api.dock(targetId, {
        pocket_id: pocket.id,
        ligand_source: "smiles",
        ligand_ref: smiles.trim(),
      });
      setSmiles("");
      refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Docking failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="space-y-3">
      <h3 className="text-sm font-semibold text-slate-900">Docking (AutoDock Vina)</h3>
      {!pocket ? (
        <p className="text-xs text-slate-400">
          Select or add a binding pocket first — docking needs a box to search.
        </p>
      ) : (
        <form onSubmit={dock} className="rounded-lg bg-white p-4 ring-1 ring-slate-200">
          <label className="block text-xs text-slate-500">Ligand SMILES</label>
          <input
            value={smiles}
            onChange={(e) => setSmiles(e.target.value)}
            placeholder="e.g. C[C@]12CC[C@H]3... (testosterone)"
            className="mb-2 w-full rounded border border-slate-300 px-2 py-1 font-mono text-xs"
          />
          <button
            type="submit"
            disabled={busy || !smiles.trim()}
            className="rounded bg-pocket px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
          >
            {busy ? "Docking (CPU, up to a few minutes)…" : "Dock into this pocket"}
          </button>
          {error && <p className="mt-2 text-xs text-red-600">{error}</p>}
          <p className="mt-2 text-xs text-slate-400">
            Box center [{pocket.definition.center?.map((n) => n.toFixed(1)).join(", ")}]. Each run
            records the engine version, box, seed and parameters.
          </p>
        </form>
      )}

      {runs.map((run) => (
        <RunCard key={run.id} run={run} targetId={targetId} structure={structure} />
      ))}
    </section>
  );
}

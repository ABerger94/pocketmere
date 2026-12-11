import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import type { RankingCandidate, RankingResult } from "../types";
import { ModelOutputBadge } from "./GenerationPanel";

const SUPPORT_CLS: Record<RankingCandidate["support_class"], string> = {
  measured: "bg-emerald-50 text-emerald-700",
  robust: "bg-cyan-50 text-pocket",
  moderate: "bg-slate-100 text-slate-600",
  thin: "bg-amber-50 text-amber-700",
  unranked: "bg-red-50 text-red-600",
};

function fmt(v: number | null | undefined, digits = 2): string {
  return v == null ? "—" : v.toFixed(digits);
}

export default function RankingPanel({ targetId }: { targetId: number }) {
  const [data, setData] = useState<RankingResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    setBusy(true);
    api
      .ranking(targetId)
      .then((r) => {
        setData(r);
        setError(null);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Ranking failed."))
      .finally(() => setBusy(false));
  }, [targetId]);

  useEffect(load, [load]);

  return (
    <section className="rounded-lg bg-white p-4 ring-1 ring-slate-200">
      <div className="mb-2 flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-900">
          Ranked shortlist{" "}
          <span className="text-xs font-normal text-slate-400">
            (components shown individually — no composite score)
          </span>
        </h3>
        <div className="flex gap-2">
          <button
            onClick={load}
            disabled={busy}
            className="rounded border border-slate-300 px-2 py-1 text-xs text-slate-600 disabled:opacity-50"
          >
            {busy ? "Refreshing…" : "Refresh"}
          </button>
          <a
            href={api.reportUrl(targetId)}
            download
            className="rounded bg-pocket px-2 py-1 text-xs font-medium text-white"
          >
            Download report (.md)
          </a>
        </div>
      </div>

      {error && <p className="text-xs text-red-600">{error}</p>}
      {data && data.candidates.length === 0 && (
        <p className="text-xs text-slate-400">
          No docked candidates yet. Dock a ligand above and it will appear here with its
          score, uncertainty, evidence quality, and flags.
        </p>
      )}
      {data && data.candidates.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-slate-400">
              <tr>
                <th className="py-1 pr-2">#</th>
                <th className="pr-2">Candidate</th>
                <th className="pr-2">Binding support</th>
                <th className="pr-2">Property coverage</th>
                <th className="pr-2">Best affinity</th>
                <th className="pr-2">Uncertainty</th>
                <th className="pr-2">Adjusted</th>
                <th>Flags / notes</th>
              </tr>
            </thead>
            <tbody>
              {data.candidates.map((c) => (
                <tr key={c.candidate_key} className="border-t border-slate-100 align-top">
                  <td className="py-1.5 pr-2 text-slate-500">{c.rank ?? "—"}</td>
                  <td className="max-w-[14rem] py-1.5 pr-2">
                    <span className="break-all font-medium text-slate-700">{c.label}</span>
                    {c.is_model_output && c.generation && (
                      <span className="mt-0.5 block">
                        <ModelOutputBadge
                          label={`model output · ${c.generation.generator_name} run ${c.generation.run_id}`}
                        />
                      </span>
                    )}
                    <span className="block text-[10px] text-slate-400">
                      {c.n_successful_runs}/{c.n_runs} runs ok
                      {c.engine ? ` · ${c.engine}` : ""}
                    </span>
                    {c.measured_activity && (
                      <span className="block text-[10px] text-emerald-600">
                        measured {c.measured_activity.activity_type}{" "}
                        {c.measured_activity.activity_value}{" "}
                        {c.measured_activity.activity_unit} (
                        {c.measured_activity.chembl_molecule_id})
                      </span>
                    )}
                  </td>
                  <td className="py-1.5 pr-2">
                    <span className={`rounded px-1.5 py-0.5 ${SUPPORT_CLS[c.support_class]}`}>
                      {c.support_class}
                    </span>
                  </td>
                  <td className="py-1.5 pr-2 text-slate-600">
                    {c.property_coverage.status}{" "}
                    <span className="text-[10px] text-slate-400">
                      ({c.property_coverage.n_present}/{c.property_coverage.n_total} ADMET)
                    </span>
                  </td>
                  <td className="py-1.5 pr-2 font-mono text-slate-700">
                    {fmt(c.best_affinity_kcal_mol, 3)}
                  </td>
                  <td className="py-1.5 pr-2 font-mono text-slate-700">
                    {fmt(c.uncertainty_kcal_mol, 3)}
                    {c.replicate_note && (
                      <span className="block font-sans text-[10px] text-slate-400">
                        {c.replicate_note}
                      </span>
                    )}
                  </td>
                  <td className="py-1.5 pr-2 font-mono text-slate-700">
                    {fmt(c.adjusted_affinity_kcal_mol, 3)}
                  </td>
                  <td className="py-1.5">
                    {c.flags.map((f) => (
                      <span key={f.kind} className="block text-amber-700">
                        ⚠ {f.detail}
                      </span>
                    ))}
                    <span className="block text-[10px] text-slate-400">
                      ADMET: {c.admet_status}
                    </span>
                    {c.explanation && (
                      <span className="block text-[10px] text-slate-500">{c.explanation}</span>
                    )}
                    {c.failed_runs.map((f) => (
                      <span key={f.run_id} className="block text-[10px] text-red-500">
                        run {f.run_id}: {f.status}
                        {f.status_detail ? ` (${f.status_detail})` : ""}
                      </span>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-[10px] text-slate-400">
            Affinities in kcal/mol (Vina). {data.method}
          </p>
        </div>
      )}
    </section>
  );
}

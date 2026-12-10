import { useEffect, useState } from "react";
import { api } from "../api";
import type { AdmetPrediction, AdmetResult } from "../types";

function applicabilityBadge(a: string): { text: string; cls: string } {
  switch (a) {
    case "in_domain":
      return { text: "in domain", cls: "bg-emerald-50 text-emerald-700" };
    case "near_domain":
      return { text: "near domain", cls: "bg-amber-50 text-amber-700" };
    default:
      return { text: "out of domain · low evidence", cls: "bg-slate-200 text-slate-500" };
  }
}

function Row({ p }: { p: AdmetPrediction }) {
  const out = p.applicability === "out_of_domain";
  const badge = applicabilityBadge(p.applicability);
  const concerning = p.higher_is_concerning && p.value >= 0.5;
  return (
    <div className={`rounded-lg p-3 ring-1 ring-slate-200 ${out ? "opacity-60" : "bg-white"}`}>
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="text-sm font-medium text-slate-900">{p.label}</div>
          <div className="text-xs text-slate-400">
            {p.model_name} · {p.training_data}
          </div>
        </div>
        <div className="text-right">
          <div className={`font-mono text-base ${concerning ? "text-amber-700" : "text-slate-900"}`}>
            {p.value}
            {p.uncertainty != null && (
              <span className="text-xs text-slate-400"> ± {p.uncertainty}</span>
            )}
          </div>
          <div className="text-xs text-slate-400">{p.unit}</div>
        </div>
      </div>
      <div className="mt-2 flex items-center gap-2">
        <span className={`rounded px-2 py-0.5 text-xs ${badge.cls}`}>{badge.text}</span>
        <span className="text-xs text-slate-400">
          uncertainty: {p.uncertainty_kind.replace("_", " ")}
        </span>
      </div>
    </div>
  );
}

export default function PropertyPanel({ moleculeId }: { moleculeId: number }) {
  const [result, setResult] = useState<AdmetResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setResult(null);
    setError(null);
    setBusy(true);
    api
      .computeAdmet(moleculeId, "baseline")
      .then((r) => !cancelled && setResult(r))
      .catch((e) => !cancelled && setError(e instanceof Error ? e.message : "ADMET failed"))
      .finally(() => !cancelled && setBusy(false));
    return () => {
      cancelled = true;
    };
  }, [moleculeId]);

  return (
    <div className="rounded-lg bg-white p-4 ring-1 ring-slate-200">
      <div className="mb-1 flex items-baseline justify-between">
        <h3 className="text-sm font-semibold text-slate-900">Predicted ADMET</h3>
        {result?.ready && <span className="text-xs text-slate-500">backend: {result.backend}</span>}
      </div>
      <p className="mb-3 text-xs text-amber-700">
        Model estimates with stated uncertainty — not measured values, and not a claim that this
        candidate is safe or effective.
      </p>

      {busy && <p className="text-sm text-slate-400">Running models…</p>}
      {error && <p className="text-sm text-red-600">{error}</p>}
      {result && !result.ready && (
        <p className="text-sm text-slate-500" data-testid="admet-not-ready">
          {result.note ?? "No trained models."} Run <code>pocketmere train-admet</code> on the host.
        </p>
      )}
      {result?.ready && (
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2" data-testid="admet-grid">
          {result.predictions.map((p) => (
            <Row key={p.endpoint} p={p} />
          ))}
        </div>
      )}
    </div>
  );
}

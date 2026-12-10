import { useEffect, useState } from "react";
import { api } from "../api";
import type { AdmetBackend, AdmetPrediction, AdmetResult } from "../types";

function backendLabel(name: string): string {
  if (name === "chemprop") return "Chemprop (D-MPNN)";
  if (name === "baseline") return "Baseline (RF)";
  return name;
}

// "Chemprop first" (Alek's M2 ruling): prefer a trained Chemprop ensemble,
// otherwise the backend with the most endpoints trained, otherwise baseline.
function pickDefault(backends: AdmetBackend[]): string {
  const cp = backends.find((b) => b.name === "chemprop");
  if (cp && cp.endpoints_ready.length > 0) return "chemprop";
  const ready = [...backends]
    .filter((b) => b.endpoints_ready.length > 0)
    .sort((a, b) => b.endpoints_ready.length - a.endpoints_ready.length);
  if (ready.length > 0) return ready[0].name;
  return "baseline";
}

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
  const [backends, setBackends] = useState<AdmetBackend[]>([]);
  const [backend, setBackend] = useState<string | null>(null);

  // Load the available backends once and choose the default (Chemprop first).
  useEffect(() => {
    let cancelled = false;
    api
      .admetBackends()
      .then((info) => {
        if (cancelled) return;
        setBackends(info.backends);
        setBackend((cur) => cur ?? pickDefault(info.backends));
      })
      .catch(() => !cancelled && setBackend((cur) => cur ?? "baseline"));
    return () => {
      cancelled = true;
    };
  }, []);

  // Compute whenever the molecule or the chosen backend changes.
  useEffect(() => {
    if (!backend) return;
    let cancelled = false;
    setResult(null);
    setError(null);
    setBusy(true);
    api
      .computeAdmet(moleculeId, backend)
      .then((r) => !cancelled && setResult(r))
      .catch((e) => !cancelled && setError(e instanceof Error ? e.message : "ADMET failed"))
      .finally(() => !cancelled && setBusy(false));
    return () => {
      cancelled = true;
    };
  }, [moleculeId, backend]);

  return (
    <div className="rounded-lg bg-white p-4 ring-1 ring-slate-200">
      <div className="mb-1 flex items-baseline justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-900">Predicted ADMET</h3>
        {backends.length > 1 && backend && (
          <label className="flex items-center gap-1 text-xs text-slate-500">
            <span>model</span>
            <select
              className="rounded border border-slate-300 bg-white px-1 py-0.5 text-xs text-slate-700"
              value={backend}
              onChange={(e) => setBackend(e.target.value)}
              data-testid="admet-backend-select"
            >
              {backends.map((b) => (
                <option key={b.name} value={b.name}>
                  {backendLabel(b.name)}
                  {b.endpoints_ready.length === 0 ? " — not trained" : ""}
                </option>
              ))}
            </select>
          </label>
        )}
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

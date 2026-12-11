import { useEffect, useState } from "react";
import { api } from "../api";
import type {
  GenerationCandidate,
  GenerationRun,
  GeneratorInfo,
  Pocket,
} from "../types";

const FINASTERIDE =
  "CC(C)(C)NC(=O)[C@H]1CC[C@H]2[C@@H]3CC[C@H]4NC(=O)C=C[C@]4(C)[C@H]3CC[C@]12C";

interface Props {
  targetId: number;
  pocket: Pocket | undefined;
  onDocked: () => void;
}

export function ModelOutputBadge({ label }: { label?: string }) {
  return (
    <span className="rounded bg-violet-50 px-1.5 py-0.5 text-[10px] font-medium text-violet-700">
      {label ?? "model output"}
    </span>
  );
}

function CandidateRow({
  cand,
  targetId,
  pocket,
  onDocked,
}: {
  cand: GenerationCandidate;
  targetId: number;
  pocket: Pocket | undefined;
  onDocked: () => void;
}) {
  const [busy, setBusy] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  async function admet() {
    setBusy("admet");
    setNote(null);
    try {
      const r = await api.computeAdmet(cand.molecule_id);
      setNote(
        r.ready
          ? `ADMET computed (${r.predictions.length} endpoints, ${r.backend}) — see ranking flags.`
          : (r.note ?? "ADMET backend not trained."),
      );
      onDocked();
    } catch (e) {
      setNote(e instanceof Error ? e.message : "ADMET failed.");
    } finally {
      setBusy(null);
    }
  }

  async function dock() {
    if (!pocket) return;
    setBusy("dock");
    setNote(null);
    try {
      const run = await api.dock(targetId, {
        pocket_id: pocket.id,
        ligand_source: "library",
        ligand_ref: String(cand.molecule_id),
      });
      const best = run.poses.length
        ? Math.min(...run.poses.map((p) => p.affinity_kcal_mol))
        : null;
      setNote(
        run.status === "ok" && best != null
          ? `Docked: best ${best.toFixed(2)} kcal/mol (run ${run.id}) — see ranked shortlist.`
          : `Dock ${run.status}${run.status_detail ? `: ${run.status_detail}` : ""}`,
      );
      onDocked();
    } catch (e) {
      setNote(e instanceof Error ? e.message : "Docking failed.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <tr className="border-t border-slate-100 align-top">
      <td className="py-1.5 pr-2 text-slate-500">{cand.rank_in_run}</td>
      <td className="max-w-[16rem] py-1.5 pr-2">
        <ModelOutputBadge />
        <span className="block break-all font-mono text-[10px] text-slate-600">
          {cand.canonical_smiles}
        </span>
        <span className="block text-[10px] text-slate-400">
          {cand.formula}
          {cand.similarity_to_seed != null
            ? ` · similarity to seed ${cand.similarity_to_seed.toFixed(2)} (Morgan Tanimoto)`
            : ""}
          {cand.is_novel_vs_library ? " · novel vs library" : " · already in library"}
        </span>
      </td>
      <td className="py-1.5 pr-2 text-slate-600">{cand.transformation}</td>
      <td className="py-1.5">
        <div className="flex gap-1">
          <button
            onClick={admet}
            disabled={busy !== null}
            className="rounded border border-slate-300 px-2 py-0.5 text-[11px] text-slate-600 disabled:opacity-50"
          >
            {busy === "admet" ? "…" : "ADMET"}
          </button>
          <button
            onClick={dock}
            disabled={busy !== null || !pocket}
            title={pocket ? "Dock into this target's pocket" : "No pocket for this target"}
            className="rounded bg-pocket px-2 py-0.5 text-[11px] font-medium text-white disabled:opacity-50"
          >
            {busy === "dock" ? "Docking…" : "Dock"}
          </button>
        </div>
        {note && <span className="mt-1 block text-[10px] text-slate-500">{note}</span>}
      </td>
    </tr>
  );
}

export default function GenerationPanel({ targetId, pocket, onDocked }: Props) {
  const [generators, setGenerators] = useState<GeneratorInfo[]>([]);
  const [generator, setGenerator] = useState("analog-enumerator");
  const [seedSmiles, setSeedSmiles] = useState(FINASTERIDE);
  const [count, setCount] = useState(12);
  const [seed, setSeed] = useState(42);
  const [timeBudget, setTimeBudget] = useState(30);
  const [run, setRun] = useState<GenerationRun | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .generationGenerators()
      .then((r) => setGenerators(r.generators))
      .catch(() => setGenerators([]));
  }, []);

  const selected = generators.find((g) => g.name === generator);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await api.createGenerationRun({
        generator,
        seed_smiles: seedSmiles.trim(),
        count,
        seed,
        time_budget_s: timeBudget,
      });
      setRun(r);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Generation failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="rounded-lg bg-white p-4 ring-1 ring-slate-200">
      <h3 className="mb-1 text-sm font-semibold text-slate-900">
        Generate candidates{" "}
        <span className="text-xs font-normal text-slate-400">
          (model output — permanently labelled, no measured activity implied)
        </span>
      </h3>
      <p className="mb-3 text-xs text-slate-500">
        Tier L enumerates single-site analogs of a seed molecule on this CPU
        (matched-molecular-pair-style edits — not de novo AI generation).
        REINVENT4 is Tier P: it runs only where separately installed, and
        says so plainly when absent.
      </p>

      <form onSubmit={submit} className="space-y-2">
        <div className="flex flex-wrap gap-2">
          {generators.map((g) => (
            <label
              key={g.name}
              className={`flex cursor-pointer items-center gap-1.5 rounded border px-2 py-1 text-xs ${
                generator === g.name
                  ? "border-pocket bg-cyan-50 text-pocket"
                  : "border-slate-300 text-slate-600"
              }`}
            >
              <input
                type="radio"
                name="generator"
                checked={generator === g.name}
                onChange={() => setGenerator(g.name)}
              />
              {g.name} · tier {g.tier}
              {!g.available && <span className="text-amber-700">(unavailable)</span>}
            </label>
          ))}
        </div>
        {selected && !selected.available && (
          <p className="rounded bg-amber-50 px-2 py-1 text-xs text-amber-800">
            {selected.reason}
          </p>
        )}
        <label className="block text-xs text-slate-500">Seed molecule SMILES</label>
        <textarea
          value={seedSmiles}
          onChange={(e) => setSeedSmiles(e.target.value)}
          rows={2}
          className="w-full rounded border border-slate-300 px-2 py-1 font-mono text-xs"
        />
        <div className="flex flex-wrap items-end gap-3">
          <label className="text-xs text-slate-500">
            Count (≤100)
            <input
              type="number" min={1} max={100} value={count}
              onChange={(e) => setCount(Number(e.target.value))}
              className="mt-0.5 block w-20 rounded border border-slate-300 px-2 py-1 text-sm"
            />
          </label>
          <label className="text-xs text-slate-500">
            Seed
            <input
              type="number" value={seed}
              onChange={(e) => setSeed(Number(e.target.value))}
              className="mt-0.5 block w-20 rounded border border-slate-300 px-2 py-1 text-sm"
            />
          </label>
          <label className="text-xs text-slate-500">
            Time budget s (≤120)
            <input
              type="number" min={1} max={120} value={timeBudget}
              onChange={(e) => setTimeBudget(Number(e.target.value))}
              className="mt-0.5 block w-24 rounded border border-slate-300 px-2 py-1 text-sm"
            />
          </label>
          <button
            type="submit"
            disabled={busy || (selected ? !selected.available : false)}
            className="rounded bg-pocket px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
          >
            {busy ? "Generating…" : "Generate"}
          </button>
        </div>
      </form>

      {error && <p className="mt-2 text-xs text-red-600">{error}</p>}

      {run && (
        <div className="mt-4">
          <p className="text-xs text-slate-500">
            Run {run.id}: {run.generator_name} {run.generator_version} (tier{" "}
            {run.generator_tier}) · status {run.status} ·{" "}
            {run.candidates.length} candidates
            {run.pool_size != null ? ` from a pool of ${run.pool_size}` : ""}
            {run.elapsed_s != null ? ` · ${run.elapsed_s.toFixed(2)}s` : ""}
            {run.status_detail ? ` · ${run.status_detail}` : ""}
          </p>
          {run.candidates.length > 0 && (
            <div className="mt-2 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-slate-400">
                  <tr>
                    <th className="py-1 pr-2">#</th>
                    <th className="pr-2">Candidate (model output)</th>
                    <th className="pr-2">Transformation</th>
                    <th>Flow through</th>
                  </tr>
                </thead>
                <tbody>
                  {run.candidates.map((cand) => (
                    <CandidateRow
                      key={cand.id}
                      cand={cand}
                      targetId={targetId}
                      pocket={pocket}
                      onDocked={onDocked}
                    />
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

import { useEffect, useState } from "react";
import { api } from "./api";
import type { Health, Molecule } from "./types";
import MoleculeImport from "./components/MoleculeImport";
import DescriptorPanel from "./components/DescriptorPanel";
import PropertyPanel from "./components/PropertyPanel";
import Structure2D from "./components/Structure2D";
import MolstarViewer from "./components/MolstarViewer";
import Disclaimer from "./components/Disclaimer";
import TargetPanel from "./components/TargetPanel";

type Tab = "molecules" | "targets";

export default function App() {
  const [tab, setTab] = useState<Tab>("molecules");
  const [health, setHealth] = useState<Health | null>(null);
  const [seeds, setSeeds] = useState<string[]>([]);
  const [current, setCurrent] = useState<Molecule | null>(null);
  const [molblock, setMolblock] = useState<string | null>(null);
  const [library, setLibrary] = useState<Molecule[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealth(null));
    api.seeds().then((s) => setSeeds(s.names)).catch(() => undefined);
    api.listMolecules().then(setLibrary).catch(() => undefined);
  }, []);

  async function handleImport(kind: string, value: string) {
    setBusy(true);
    setError(null);
    try {
      const mol = await api.importMolecule(kind, value);
      setCurrent(mol);
      setMolblock(null);
      api.mol3d(mol.id).then(setMolblock).catch(() => setMolblock(null));
      setLibrary(await api.listMolecules());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Import failed.");
    } finally {
      setBusy(false);
    }
  }

  async function selectMolecule(mol: Molecule) {
    setCurrent(mol);
    setMolblock(null);
    setError(null);
    api.mol3d(mol.id).then(setMolblock).catch(() => setMolblock(null));
  }

  return (
    <div className="mx-auto max-w-5xl px-4 py-6">
      <header className="mb-6">
        <h1 className="text-2xl font-bold text-ink">
          Pocketmere <span className="text-pocket">·</span>{" "}
          <span className="text-base font-normal text-slate-500">molecule workspace</span>
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          A hypothesis machine for drug-discovery candidates — every number labelled with its source.
        </p>
        {health && (
          <p className="mt-1 text-xs text-slate-400">
            RDKit {health.rdkit_version} · {health.code_version} · {health.disk_free_gb} GB free
          </p>
        )}
        <nav className="mt-4 flex gap-1 border-b border-slate-200">
          {(["molecules", "targets"] as Tab[]).map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`-mb-px border-b-2 px-3 py-1.5 text-sm font-medium capitalize ${
                tab === t
                  ? "border-pocket text-pocket"
                  : "border-transparent text-slate-500 hover:text-slate-700"
              }`}
            >
              {t}
            </button>
          ))}
        </nav>
      </header>

      {tab === "targets" ? (
        <TargetPanel />
      ) : (
      <div className="grid grid-cols-1 gap-6 md:grid-cols-[22rem_1fr]">
        <aside className="space-y-4">
          <MoleculeImport onImport={handleImport} busy={busy} error={error} seeds={seeds} />

          {library.length > 0 && (
            <div className="rounded-lg bg-white p-4 ring-1 ring-slate-200">
              <h3 className="mb-2 text-sm font-semibold text-slate-900">Library</h3>
              <ul className="space-y-1">
                {library.map((m) => (
                  <li key={m.id}>
                    <button
                      onClick={() => selectMolecule(m)}
                      className={`w-full rounded px-2 py-1 text-left text-sm ${
                        current?.id === m.id ? "bg-cyan-50 text-pocket" : "text-slate-700 hover:bg-slate-50"
                      }`}
                    >
                      {m.name ?? m.canonical_smiles}{" "}
                      <span className="text-xs text-slate-400">{m.formula}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </aside>

        <main className="space-y-5">
          {current ? (
            <>
              <div>
                <h2 className="text-lg font-semibold text-slate-900">
                  {current.name ?? current.formula}
                </h2>
                <p className="break-all font-mono text-xs text-slate-500">{current.canonical_smiles}</p>
                {current.is_model_output && current.generation && (
                  <p className="mt-1">
                    <span className="rounded bg-violet-50 px-1.5 py-0.5 text-[10px] font-medium text-violet-700">
                      model output · {current.generation.generator_name}{" "}
                      {current.generation.generator_version} · run{" "}
                      {current.generation.run_id} · {current.generation.transformation}
                    </span>
                  </p>
                )}
                <p className="text-xs text-slate-400">
                  {current.formula}
                  {current.inchikey ? ` · ${current.inchikey}` : ""} · source: {current.source_label}
                  {current.source_ref ? ` (${current.source_ref})` : ""}
                </p>
              </div>

              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <section>
                  <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-400">2D structure</h3>
                  <Structure2D moleculeId={current.id} name={current.name ?? current.formula} />
                </section>
                <section>
                  <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-400">3D conformer (Mol*)</h3>
                  <MolstarViewer molblock={molblock} label={current.name ?? current.formula} />
                </section>
              </div>

              <DescriptorPanel molecule={current} />
              <PropertyPanel moleculeId={current.id} />
            </>
          ) : (
            <div className="rounded-lg border-2 border-dashed border-slate-200 p-10 text-center text-slate-400">
              Import a molecule (try <span className="font-medium text-slate-600">aspirin</span> or{" "}
              <span className="font-medium text-slate-600">caffeine</span>) to see its 2D and 3D structure and descriptors.
            </div>
          )}
        </main>
      </div>
      )}

      {health?.disclaimer && <Disclaimer text={health.disclaimer} />}
    </div>
  );
}

import { useState } from "react";

type Kind = "smiles" | "name" | "molblock";

interface Props {
  onImport: (kind: Kind, value: string) => void;
  busy: boolean;
  error: string | null;
  seeds: string[];
}

export default function MoleculeImport({ onImport, busy, error, seeds }: Props) {
  const [kind, setKind] = useState<Kind>("name");
  const [value, setValue] = useState("aspirin");

  const placeholder =
    kind === "smiles"
      ? "e.g. CC(=O)Oc1ccccc1C(=O)O"
      : kind === "name"
        ? "e.g. aspirin"
        : "paste a MOL block (V2000)";

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (value.trim()) onImport(kind, value.trim());
  }

  return (
    <form onSubmit={submit} className="rounded-lg bg-white p-4 ring-1 ring-slate-200">
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap gap-2">
          {(["name", "smiles", "molblock"] as Kind[]).map((k) => (
            <button
              key={k}
              type="button"
              onClick={() => setKind(k)}
              className={`rounded-full px-3 py-1 text-sm ${
                kind === k ? "bg-pocket text-white" : "bg-slate-100 text-slate-600"
              }`}
            >
              {k === "smiles" ? "SMILES" : k === "name" ? "Name" : "MOL block"}
            </button>
          ))}
        </div>

        {kind === "molblock" ? (
          <textarea
            value={value}
            onChange={(e) => setValue(e.target.value)}
            placeholder={placeholder}
            rows={5}
            className="w-full rounded-md border border-slate-300 p-2 font-mono text-xs"
          />
        ) : (
          <input
            value={value}
            onChange={(e) => setValue(e.target.value)}
            placeholder={placeholder}
            className="w-full rounded-md border border-slate-300 p-2 text-sm"
          />
        )}

        <button
          type="submit"
          disabled={busy}
          className="rounded-md bg-pocket px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          {busy ? "Importing…" : "Import molecule"}
        </button>

        {kind === "name" && seeds.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            <span className="text-xs text-slate-400">known offline:</span>
            {seeds.map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => setValue(s)}
                className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600 hover:bg-slate-200"
              >
                {s}
              </button>
            ))}
          </div>
        )}

        {error && <p className="text-sm text-red-600" data-testid="import-error">{error}</p>}
      </div>
    </form>
  );
}

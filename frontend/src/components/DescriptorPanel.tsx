import type { Molecule } from "../types";

const PRETTY: Record<string, string> = {
  molecular_weight: "Molecular weight",
  logp: "logP (Crippen)",
  tpsa: "TPSA",
  rotatable_bonds: "Rotatable bonds",
  h_bond_donors: "H-bond donors",
  h_bond_acceptors: "H-bond acceptors",
  heavy_atoms: "Heavy atoms",
  aromatic_rings: "Aromatic rings",
  fraction_csp3: "Fraction Csp³",
};

function Check({ ok, children }: { ok: boolean; children: React.ReactNode }) {
  return (
    <li className="flex items-center gap-2 text-sm">
      <span className={ok ? "text-emerald-600" : "text-amber-600"}>{ok ? "✓" : "✗"}</span>
      <span className="text-slate-700">{children}</span>
    </li>
  );
}

export default function DescriptorPanel({ molecule }: { molecule: Molecule }) {
  const { descriptors, flags } = molecule;
  const modelLabel = descriptors[0]
    ? `${descriptors[0].model_name} ${descriptors[0].model_version}`
    : "RDKit";

  return (
    <div className="space-y-4">
      <div className="rounded-lg bg-white p-4 ring-1 ring-slate-200">
        <div className="mb-3 flex items-baseline justify-between">
          <h3 className="text-sm font-semibold text-slate-900">Descriptors</h3>
          {/* Provenance label — no number is shown unlabelled (design doc §5.2). */}
          <span className="text-xs text-slate-500" data-testid="descriptor-provenance">
            computed · {modelLabel} · deterministic
          </span>
        </div>
        <dl className="divide-y divide-slate-100">
          {descriptors.map((d) => (
            <div key={d.endpoint} className="flex items-center justify-between py-1.5">
              <dt className="text-sm text-slate-600">{PRETTY[d.endpoint] ?? d.endpoint}</dt>
              <dd className="text-right">
                <span className="font-mono text-sm text-slate-900">{d.value}</span>
                <span className="ml-1 text-xs text-slate-400">{d.unit}</span>
              </dd>
            </div>
          ))}
        </dl>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className="rounded-lg bg-white p-4 ring-1 ring-slate-200">
          <div className="mb-2 flex items-center justify-between">
            <h4 className="text-sm font-semibold text-slate-900">Lipinski Ro5</h4>
            <span
              className={`rounded px-2 py-0.5 text-xs ${
                flags.lipinski.passes ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"
              }`}
            >
              {flags.lipinski.passes ? "passes" : "fails"} · {flags.lipinski.violations} viol.
            </span>
          </div>
          <ul className="space-y-1">
            <Check ok={flags.lipinski.mw_le_500}>MW ≤ 500</Check>
            <Check ok={flags.lipinski.logp_le_5}>logP ≤ 5</Check>
            <Check ok={flags.lipinski.hbd_le_5}>HBD ≤ 5</Check>
            <Check ok={flags.lipinski.hba_le_10}>HBA ≤ 10</Check>
          </ul>
          <p className="mt-2 text-xs text-slate-400">{flags.lipinski.rule}</p>
        </div>

        <div className="rounded-lg bg-white p-4 ring-1 ring-slate-200">
          <div className="mb-2 flex items-center justify-between">
            <h4 className="text-sm font-semibold text-slate-900">Veber</h4>
            <span
              className={`rounded px-2 py-0.5 text-xs ${
                flags.veber.passes ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"
              }`}
            >
              {flags.veber.passes ? "passes" : "fails"}
            </span>
          </div>
          <ul className="space-y-1">
            <Check ok={flags.veber.rotatable_bonds_le_10}>Rotatable bonds ≤ 10</Check>
            <Check ok={flags.veber.tpsa_le_140}>TPSA ≤ 140 Å²</Check>
          </ul>
          <p className="mt-2 text-xs text-slate-400">{flags.veber.rule}</p>
        </div>
      </div>

      <p className="text-xs text-slate-400">
        Flags are individual property checks, not a verdict on whether this candidate works — Pocketmere
        reports each criterion so nothing hides behind a single pass/fail.
      </p>
    </div>
  );
}

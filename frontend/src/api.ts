import type {
  AdmetBackendsInfo,
  AdmetResult,
  DockingRun,
  GenerationRun,
  GeneratorInfo,
  Health,
  Molecule,
  RankingResult,
  Target,
  TargetBundle,
} from "./types";

async function jsonOrThrow(res: Response) {
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = body.detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  return res.json();
}

export const api = {
  health: (): Promise<Health> => fetch("/api/health").then(jsonOrThrow),

  seeds: (): Promise<{ names: string[]; note: string }> =>
    fetch("/api/seeds").then(jsonOrThrow),

  importMolecule: (kind: string, value: string, name?: string): Promise<Molecule> =>
    fetch("/api/molecules", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ kind, value, name }),
    }).then(jsonOrThrow),

  listMolecules: (): Promise<Molecule[]> => fetch("/api/molecules").then(jsonOrThrow),

  svgUrl: (id: number) => `/api/molecules/${id}/svg`,

  admetBackends: (): Promise<AdmetBackendsInfo> =>
    fetch("/api/admet/backends").then(jsonOrThrow),

  computeAdmet: (id: number, backend = "baseline"): Promise<AdmetResult> =>
    fetch(`/api/molecules/${id}/admet?backend=${backend}`, { method: "POST" }).then(jsonOrThrow),

  mol3d: (id: number): Promise<string> =>
    fetch(`/api/molecules/${id}/mol3d`).then((r) => {
      if (!r.ok) throw new Error(`3D fetch failed: ${r.status}`);
      return r.text();
    }),

  listTargets: (): Promise<{ targets: Target[] }> =>
    fetch("/api/targets").then(jsonOrThrow),

  importTarget: (body: {
    chembl_target_id?: string;
    query?: string;
    pdb_id?: string;
    max_ligands?: number;
  }): Promise<Record<string, unknown>> =>
    fetch("/api/targets/import", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then(jsonOrThrow),

  getTarget: (id: number): Promise<TargetBundle> =>
    fetch(`/api/targets/${id}`).then(jsonOrThrow),

  targetStructureUrl: (targetId: number, structureId: number) =>
    `/api/targets/${targetId}/structure/${structureId}`,

  dock: (
    targetId: number,
    body: {
      pocket_id: number;
      ligand_source: "smiles" | "library" | "cocrystal";
      ligand_ref: string;
      exhaustiveness?: number;
      num_modes?: number;
      seed?: number;
      timeout_s?: number;
    },
  ): Promise<DockingRun> =>
    fetch(`/api/targets/${targetId}/dock`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then(jsonOrThrow),

  listDockingRuns: (targetId: number): Promise<{ runs: DockingRun[] }> =>
    fetch(`/api/targets/${targetId}/docking`).then(jsonOrThrow),

  poseSdfUrl: (poseId: number) => `/api/docking/poses/${poseId}/sdf`,

  ranking: (targetId: number): Promise<RankingResult> =>
    fetch(`/api/targets/${targetId}/ranking`).then(jsonOrThrow),

  reportUrl: (targetId: number) => `/api/targets/${targetId}/report.md`,

  generationGenerators: (): Promise<{ generators: GeneratorInfo[]; note: string }> =>
    fetch("/api/generation/generators").then(jsonOrThrow),

  createGenerationRun: (body: {
    generator: string;
    seed_smiles?: string;
    seed_molecule_id?: number;
    count?: number;
    seed?: number;
    time_budget_s?: number;
  }): Promise<GenerationRun> =>
    fetch("/api/generation/runs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then(jsonOrThrow),
};
